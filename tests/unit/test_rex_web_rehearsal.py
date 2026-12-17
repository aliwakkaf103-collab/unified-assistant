"""Synthetic checks for a read-only Vercel rehearsal. No external transport."""
import contextlib
import importlib
import json
import subprocess
import sys
import tomllib
from unittest.mock import Mock
from urllib.parse import urlunsplit
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

import pilot_rehearsal as rehearsal
from pilot_rehearsal_assets import ASSETS, SCRIPT_PATH, STYLE_PATH
from scripts import check_rex_vercel_output as build_check
from scripts import prepare_rex_web_rehearsal as package
from app.config import validate_security_config

HOST = 'rex-rehearsal-fixture.vercel.app'
DB_HOST = 'ep-inert-rehearsal.example.neon.tech'
DB_NAME = 'rex_rehearsal_fixture'
ROLE = 'rex_rehearsal_reader'


def fixture_connection_input(role=ROLE, extra=''):
    # Generated in memory for parser-only tests. No such login or endpoint exists.
    inert = uuid4().hex
    return urlunsplit(('postgresql', f'{role}:{inert}@{DB_HOST}', '/' + DB_NAME, extra, ''))


@pytest.fixture
def configured(monkeypatch, tmp_path):
    for key in ('OPENAI_API_KEY', 'GEMINI_API_KEY', 'TELEGRAM_BOT_TOKEN', 'TELEGRAM_WEBHOOK_SECRET',
                'A30_PILOT_RECEIPT_KEY', 'A30_PILOT_TELEGRAM_OWNER_ID', 'A30_PILOT_TELEGRAM_TENANT_SLUG'):
        monkeypatch.delenv(key, raising=False)
    for key in list(rehearsal.os.environ):
        if key.startswith('PG'):
            monkeypatch.delenv(key, raising=False)
    env = {
        'APP_ENV': 'staging', 'VERCEL_ENV': 'preview', 'VERCEL_TARGET_ENV': 'preview', 'VERCEL_URL': HOST,
        'A30_REX_WEB_REHEARSAL': '1', 'A30_PILOT_RECEIPT_MODE': 'safe_stop', 'MODEL_PROVIDER': 'disabled',
        'DATABASE_URL': fixture_connection_input(),
        'A30_REX_REHEARSAL_DB_HOST': DB_HOST, 'A30_REX_REHEARSAL_DB_NAME': DB_NAME,
    }
    for k,v in env.items():
        monkeypatch.setenv(k,v)
    return env


@pytest.mark.parametrize(('key', 'value'), [
    ('APP_ENV', 'production'), ('APP_ENV', 'development'), ('VERCEL_ENV', 'production'),
    ('VERCEL_TARGET_ENV', 'production'), ('VERCEL_URL', 'https://not-an-origin.invalid'),
    ('A30_REX_WEB_REHEARSAL', '0'), ('MODEL_PROVIDER', 'gemini'), ('A30_PILOT_RECEIPT_MODE', 'active'),
    ('OPENAI_API_KEY', 'inert-fixture'), ('GEMINI_API_KEY', 'inert-fixture'),
    ('POSTHOG_PROJECT_TOKEN', 'inert-fixture'), ('PGHOSTADDR', '127.0.0.1'),
    ('TELEGRAM_BOT_TOKEN', 'inert-fixture'), ('TELEGRAM_WEBHOOK_SECRET', 'inert-fixture'),
    ('A30_PILOT_RECEIPT_KEY', 'inert-fixture'), ('A30_PILOT_TELEGRAM_OWNER_ID', '101'),
    ('A30_PILOT_TELEGRAM_TENANT_SLUG', 'not-authorized'),
    ('A30_REX_REHEARSAL_DB_HOST', 'ep-stale.example.neon.tech'),
    ('A30_REX_REHEARSAL_DB_NAME', 'rex_rehearsal_stale'),
    ('DATABASE_URL', fixture_connection_input(role='other_role')),
    ('DATABASE_URL', fixture_connection_input(extra='hostaddr=127.0.0.1')),
])
def test_preview_configuration_rejects_wrong_profile_or_cross_environment_state(configured, monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    with pytest.raises(RuntimeError):
        rehearsal.create_rehearsal_app()


def test_general_startup_does_not_accept_preview_as_a_provider_exception(configured, monkeypatch):
    monkeypatch.setenv('APP_SECRET_KEY', str(uuid4()))
    monkeypatch.setenv('CORS_ALLOWED_ORIGINS', f'https://{HOST}')
    with pytest.raises(RuntimeError, match='MODEL_PROVIDER'):
        validate_security_config()


def test_guarded_preview_never_mounts_general_work_or_app_sign_in(configured, monkeypatch):
    probe = Mock()
    monkeypatch.setattr(rehearsal, '_probe_database', probe)
    before = sys.modules.get('app.main')
    app = rehearsal.create_rehearsal_app()
    assert sys.modules.get('app.main') is before
    url = f'https://{HOST}'
    monkeypatch.delitem(sys.modules, 'pilot_rehearsal_vercel', raising=False)
    monkeypatch.setattr(rehearsal, 'create_rehearsal_app', lambda: app)
    try:
        assert importlib.import_module('pilot_rehearsal_vercel').app is app
    finally:
        sys.modules.pop('pilot_rehearsal_vercel', None)
    with contextlib.closing(TestClient(app, base_url=url)) as unstarted:
        res = unstarted.get('/')
        assert res.status_code == 503 and res.headers['cache-control'] == 'no-store'
    with TestClient(app, base_url=url) as started:
        for path in ('/', '/index.html', *ASSETS):
            res = started.get(path)
            assert res.status_code == 200 and res.headers['cache-control'] == 'no-store'
            assert "connect-src 'none'; worker-src 'none'" in res.headers['content-security-policy']
        assert started.get('/api/v1/readyz').json() == {'data': {'startup': 'complete', 'profile': 'rex-web-rehearsal'}}
        markup = started.get('/').text
        assert 'This is not the Rex sign-in page or chat app.' in markup
        assert '<form' not in markup and 'posthog' not in markup and SCRIPT_PATH in markup and STYLE_PATH in markup
        for headers in ({'If-None-Match': '*'}, {'Range': 'bytes=0-2'}):
            asset = started.get(SCRIPT_PATH, headers=headers)
            assert asset.status_code == 200 and asset.content == ASSETS[SCRIPT_PATH][0]
            assert started.get(SCRIPT_PATH, headers={**headers, 'Host': 'wrong-tenant.vercel.app'}).status_code == 403
        assert started.head(SCRIPT_PATH).content == b''
        for method, path in (
            ('POST', '/api/v1/auth/session'), ('POST', '/api/v1/auth/register'), ('GET', '/api/v1/me'),
            ('POST', '/api/v1/conversations'), ('POST', '/api/v1/conversations/00000000-0000-0000-0000-000000000000/messages'),
            ('POST', '/api/v1/channels/telegram/webhook/fixture'), ('GET', '/api/v1/openapi.json'),
            ('GET', '/assets/unintended.js.map'), ('GET', '/assets/unmanifested.js'), ('GET', '/register'),
            ('GET', '/api/v1/auth/session-state'), ('POST', '/sw.js'),
        ):
            assert started.request(method, path).status_code == 403
        assert started.get('/', headers={'Host': 'wrong-tenant.vercel.app', 'X-Forwarded-Host': HOST}).status_code == 403
        assert started.get('/', headers=[('Host', HOST), ('Host', HOST)]).status_code == 403
    assert sys.modules.get('app.main') is before
    probe.assert_called_once()


def test_rehearsal_database_refusal_never_opens_http(configured, monkeypatch):
    refusal = Mock(side_effect=RuntimeError('synthetic database refusal'))
    monkeypatch.setattr(rehearsal, '_probe_database', refusal)
    app = rehearsal.create_rehearsal_app()
    url = f'https://{HOST}'
    with pytest.raises(RuntimeError, match='synthetic database refusal'):
        with TestClient(app, base_url=url):
            pytest.fail('database refusal opened the rehearsal lifecycle')
    with contextlib.closing(TestClient(app, base_url=url)) as client:
        res = client.get('/api/v1/readyz')
        assert res.status_code == 503 and res.headers['cache-control'] == 'no-store'
        assert res.json()['error']['code'] == 'PILOT_NOT_READY'
    refusal.assert_called_once()


@pytest.mark.parametrize('transport_fault', ['TLS hostname mismatch', 'TLS root rejected', 'channel binding unavailable'])
def test_connection_refusal_never_includes_credentials(configured, monkeypatch, transport_fault):
    cfg = rehearsal._settings()
    connect = Mock(side_effect=rehearsal.psycopg.OperationalError(f'{transport_fault}: {configured["DATABASE_URL"]}'))
    monkeypatch.setattr(rehearsal.psycopg, 'connect', connect)
    with pytest.raises(RuntimeError, match='^Rex rehearsal database verification failed') as exc:
        rehearsal._probe_database(cfg)
    assert cfg.password not in str(exc.value) and cfg.password not in repr(cfg)
    assert exc.value.__suppress_context__
    assert connect.call_args.kwargs['sslmode'] == 'verify-full'
    assert connect.call_args.kwargs['sslrootcert'] == 'system'
    assert connect.call_args.kwargs['channel_binding'] == 'require'
    assert connect.call_args.kwargs['gssencmode'] == 'disable'


@pytest.mark.parametrize('missing', ['VERCEL_ENV', 'VERCEL_TARGET_ENV', 'A30_REX_WEB_REHEARSAL'])
def test_packaged_entrypoint_fails_closed_when_required_flag_is_missing(configured, tmp_path, missing):
    dest = tmp_path / 'dedicated-upload'
    package.prepare(dest)
    env = {key: val for key, val in configured.items() if key != missing}
    result = subprocess.run([sys.executable, '-c', 'import pilot_rehearsal_vercel'], cwd=dest, env=env,
                            capture_output=True, text=True, timeout=15)
    assert result.returncode and 'requires the explicit staging and Vercel Preview profile' in result.stderr
    assert 'ModuleNotFoundError' not in result.stderr and 'pilot_vercel.py' not in result.stderr


def test_missing_app_environment_refuses_before_probe_or_ordinary_rex_import(configured, tmp_path):
    dest = tmp_path / 'dedicated-upload'
    package.prepare(dest)
    # `configured` is an explicit inert fixture, not a copy of the parent process environment.
    child_env = {key: value for key, value in configured.items() if key != 'APP_ENV'}
    check = """
import os
import sys
from unittest.mock import Mock

import psycopg

assert 'APP_ENV' not in os.environ
ordinary_roots = {'pilot_vercel', 'pilot_ingress', 'app', 'worker', 'providers'}
ordinary_attempts = []

class RejectOrdinaryRuntime:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.partition('.')[0] in ordinary_roots:
            ordinary_attempts.append(fullname)
            raise AssertionError('Ordinary Rex must not be imported')

sys.meta_path.insert(0, RejectOrdinaryRuntime())
connect = Mock(side_effect=AssertionError('Unexpected database connection'))
psycopg.connect = connect

import pilot_rehearsal

probe = Mock(side_effect=AssertionError('Unexpected database probe'))
pilot_rehearsal._probe_database = probe
try:
    import pilot_rehearsal_vercel
except RuntimeError as exc:
    assert str(exc) == 'The read-only Rex rehearsal requires the explicit staging and Vercel Preview profile'
else:
    raise AssertionError('Expected missing APP_ENV to block the dedicated entrypoint')
probe.assert_not_called()
connect.assert_not_called()
assert not ordinary_attempts
assert not any(name.partition('.')[0] in ordinary_roots for name in sys.modules)
"""
    result = subprocess.run([sys.executable, '-B', '-c', check], cwd=dest, env=child_env,
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr


def test_staged_package_contains_only_exact_probe_sources_and_inert_public_assets(tmp_path):
    dest = tmp_path / 'dedicated-upload'
    package.prepare(dest)
    descriptor = tomllib.loads((dest / 'pyproject.toml').read_text())
    assert descriptor['tool']['vercel']['entrypoint'] == 'pilot_rehearsal_vercel:app'
    assert set(p.relative_to(dest).as_posix() for p in dest.rglob('*') if p.is_file()) == {
        'pilot_rehearsal_vercel.py', 'pilot_rehearsal.py', 'pilot_rehearsal_assets.py', 'pilot_startup.py',
        'pyproject.toml', 'vercel.json', *('public' + path for path in ASSETS),
    }
    edge = json.loads((dest / 'vercel.json').read_text())
    assert set(edge) == {'framework', 'headers'} and edge['framework'] == 'fastapi'
    assert [rule['source'] for rule in edge['headers']] == sorted(ASSETS)
    for rule in edge['headers']:
        assert len(rule['headers']) == 7
        assert {h['key'].lower(): h['value'] for h in rule['headers']} == {
            'cache-control': 'no-store', 'content-security-policy': rehearsal._CSP.decode('ascii'),
            'cdn-cache-control': 'no-store', 'vercel-cdn-cache-control': 'no-store',
            'content-type': ASSETS[rule['source']][1] + '; charset=utf-8',
            'x-content-type-options': 'nosniff', 'x-robots-tag': 'noindex, nofollow',
        }
    for path, (data, _) in ASSETS.items():
        assert (dest / ('public' + path)).read_bytes() == data
    assert all('posthog' not in dep.lower() and 'openai' not in dep.lower() for dep in descriptor['project']['dependencies'])
    with pytest.raises(FileExistsError):
        package.prepare(dest)


@pytest.mark.parametrize(('kind', 'index'), [
    ('post-shadow', 0), ('cache-overlap', 0), ('javascript-mime', 0), ('conditional-rewrite', 6),
    ('duplicate-header-rule', 3),
])
def test_generated_route_gate_rejects_shadows_and_header_overrides(kind, index):
    rules = build_check.expected_routes()
    build_check.verify_routes(rules)
    if kind == 'post-shadow':
        rules.insert(0, {'src': '/api/(.*)', 'methods': ['POST'], 'status': 418})
    elif kind == 'cache-overlap':
        rules.insert(0, {'src': '/assets/(.*)', 'headers': {'Cache-Control': 'public'}, 'continue': True})
    elif kind == 'javascript-mime':
        assert rules[0]['headers']['Content-Type'] == 'text/javascript; charset=utf-8'
        rules[0]['headers']['Content-Type'] = 'text/plain'
    elif kind == 'conditional-rewrite':
        rules[-1]['methods'] = ['GET']
    else:
        rules.insert(3, rules[0].copy())
    with pytest.raises(RuntimeError, match=f'^Route rule {index} '):
        build_check.verify_routes(rules)
