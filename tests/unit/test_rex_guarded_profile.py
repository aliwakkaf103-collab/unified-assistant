"""Local defensive checks for the private Rex profile; all transports are fixtures."""
import importlib
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import conversations_api as chat, rex_pilot_limits, telegram_channel as telegram, telegram_pilot_pg as ledger
from app.db import db_session, init_db
from app.session_state_api import register_session_state
from pilot_ingress import PilotIngress, PilotStartupGate, create_app
from pilot_web_scope import PilotWebScope

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize('target', ['container', 'vercel'])
def test_shared_target_route_matrix(monkeypatch, target):
    app = FastAPI()
    monkeypatch.setenv("A30_PILOT_RECEIPT_MODE", "safe_stop" if target == "container" else "active")
    register_session_state(app)
    monkeypatch.setenv('A30_REX_PRIVATE_CHAT_ONLY', '0')
    monkeypatch.setenv('A30_PILOT_DURABLE_TELEGRAM', 'false')
    monkeypatch.setenv('A30_PILOT_RECEIPT_STORE', 'redis')
    monkeypatch.setenv('A30_TEXT_ONLY_PILOT', 'false')
    monkeypatch.setenv('A30_WORKER_DISABLED', 'false')
    monkeypatch.setenv('A30_PUBLIC_PROVIDER_LOOKUPS', 'true')
    monkeypatch.delenv('A30_PILOT_TELEGRAM_OWNER_ID', raising=False)
    monkeypatch.delenv('TELEGRAM_WEBHOOK_SECRET', raising=False)
    monkeypatch.setenv('UNIFIED_WEB_DIST', '/unused-fixture')
    monkeypatch.setitem(sys.modules, 'app.main', SimpleNamespace(app=app))
    monkeypatch.setattr(ledger, 'require_receipt_schema', lambda: None)
    if target == 'container':
        assert 'pilot_ingress:create_app' in (ROOT/'Dockerfile').read_text()
        selected = create_app()
    else:
        monkeypatch.delitem(sys.modules, 'pilot_vercel', raising=False)
        selected = importlib.import_module('pilot_vercel').app
        monkeypatch.delitem(sys.modules, 'pilot_vercel', raising=False)
    assert selected is app
    assert create_app() is app
    assert [m.cls for m in app.user_middleware] == [PilotStartupGate, PilotIngress, PilotWebScope]
    assert rex_pilot_limits.private_chat_only()
    assert telegram.text_only_pilot()
    assert os.environ['A30_WORKER_DISABLED'] == 'true'
    assert os.environ['A30_PUBLIC_PROVIDER_LOOKUPS'] == 'false'
    assert os.environ['A30_PILOT_DURABLE_TELEGRAM'] == 'true'
    assert os.environ['A30_PILOT_RECEIPT_STORE'] == 'postgres'
    with TestClient(app) as client:
        assert client.get('/api/v1/auth/session-state').json() == {'data':{'authenticated':False}}
        from app import session_state_api
        monkeypatch.setattr(session_state_api, '_has_verifiable_session', lambda r: r.cookies.get('fixture') == 'present')
        assert client.get('/api/v1/auth/session-state', headers={'Cookie':'fixture=present'}).json() == {'data':{'authenticated':True}}
        for path in ['/api/v1/devices/enroll','/api/v1/auth/register','/api/v1/integrations','/api/v1/control']:
            assert client.post(path, json={}).status_code == 403
        assert client.post('/api/v1/channels/telegram/webhook/pilot-fixture', json={}).status_code == 503


def test_host_build_scripts_select_pilot_mode(tmp_path):
    """Check the exact build-script environment with a fake npm, no external tools."""
    Dockerfile = (ROOT/'Dockerfile').read_text()
    assert 'RUN VITE_REX_PRIVATE_PILOT=1 npm run build' in Dockerfile
    assert 'COPY pilot_ingress.py pilot_web_scope.py /app/' in Dockerfile
    (tmp_path/'apps/web').mkdir(parents=True)
    (tmp_path/'npm').write_text('#!/bin/sh\nprintf "%s=%s\\n" "$*" "$VITE_REX_PRIVATE_PILOT"\n')
    (tmp_path/'npm').chmod(0o755)
    run = subprocess.run(['bash', str(ROOT/'scripts/build_web_vercel.sh')], cwd=tmp_path,
                         env={'PATH': f'{tmp_path}:/usr/bin:/bin','VITE_REX_PRIVATE_PILOT':'0'},
                         capture_output=True, text=True, check=True)
    assert run.stdout.splitlines()[-1] == 'run build=1'


def test_private_profile_never_uses_alternate_receipt_backend(monkeypatch):
    monkeypatch.setenv('A30_REX_PRIVATE_CHAT_ONLY','1')
    monkeypatch.setenv('A30_PILOT_RECEIPT_STORE','redis')
    transition = Mock(return_value='complete')
    monkeypatch.setattr(ledger, 'transition', transition)
    assert telegram._pilot_transition({}, 'pilot-fixture', 'receive') == 'complete'
    transition.assert_called_once_with({}, 'pilot-fixture', 'receive')


def test_linked_owner_uses_shared_chat_without_general_planner(monkeypatch, tmp_path):
    db = 'sqlite:///' + str(tmp_path/'fixtures.db')
    monkeypatch.setenv('APP_ENV','development')
    monkeypatch.setenv('DATABASE_URL',db)
    monkeypatch.setenv('A30_REX_PRIVATE_CHAT_ONLY','1')
    init_db(db)
    stamp = '2026-01-01T00:00:00Z'
    with db_session(db) as c:
        c.execute("INSERT INTO tenants(id,slug,name,created_at,updated_at) VALUES ('t','pilot-fixture','Fixture',?,?)",(stamp,stamp))
        c.execute("INSERT INTO users(id,email,display_name,password_hash,access_tier,created_at,updated_at) VALUES ('u','fixture@example.invalid','Fixture','inert','super_admin',?,?)",(stamp,stamp))
        c.execute("INSERT INTO tenant_memberships(id,tenant_id,user_id,role,status,created_at) VALUES ('m','t','u','owner','active',?)",(stamp,))
        c.execute("INSERT INTO projects(id,tenant_id,owner_id,key,name,created_at,updated_at) VALUES ('p','t','u','k','Fixture',?,?)",(stamp,stamp))
        c.execute("INSERT INTO telegram_links(id,tenant_id,user_id,chat_id,created_at) VALUES ('l','t','u','7',?)",(stamp,))
    def forbidden(*args, **kwargs):
        pytest.fail('private chat reached a non-pilot subsystem')
    monkeypatch.setattr(telegram,'_try_phone',forbidden)
    monkeypatch.setattr(telegram,'_maybe_send_voice',forbidden)
    monkeypatch.setattr(telegram,'send_typing',lambda *_:None)
    monkeypatch.setattr(chat.gmail_draft_chat,'action_intent',forbidden)
    monkeypatch.setattr(chat.public_browser_fixture,'applies',forbidden)
    reply = Mock(return_value=SimpleNamespace(body=b'{"data":{"reply_content":"Synthetic reply"}}'))
    monkeypatch.setattr(chat,'_post_message',reply)
    link = {'id':'l','user_id':'u'}
    send = Mock()
    assert telegram._chat(None, 't', '7', link, 'A harmless synthetic prompt', send) == 'replied'
    reply.assert_called_once()
    send.assert_called_once_with('7','Synthetic reply')
    assert telegram._chat(None, 't', '7', link, '/help', Mock()) == 'pilot_help'


def test_general_question_cannot_reach_brief_or_network(monkeypatch):
    from app import answer_quality, live_tools, unified_brief, unified_notes
    from helpers import dispatch
    monkeypatch.setenv('A30_REX_PRIVATE_CHAT_ONLY','1')
    def forbidden(*args, **kwargs):
        pytest.fail('private chat reached a non-pilot subsystem')
    for mod, name in [(unified_brief,'try_answer'),(unified_notes,'try_answer'),(live_tools,'web_search'),(dispatch,'answer')]:
        monkeypatch.setattr(mod,name,forbidden)
    monkeypatch.setattr(chat,'_get_smalltalk',lambda: SimpleNamespace(try_handle_sync=lambda *_a, **_kw: None))
    monkeypatch.setattr(chat,'_get_chat_router',lambda:object())
    monkeypatch.setattr(chat,'_persona_for_user',lambda *_:(False,''))
    monkeypatch.setattr(answer_quality,'build_grounding',lambda *_,**_kw:([],[]))
    monkeypatch.setattr(chat,'tracked_generate',lambda *_a,**_kw:(SimpleNamespace(content='Offline test response.'),None,None))
    conn = Mock()
    conn.execute.return_value.fetchall.return_value = [{'sender_type':'user','content':'An ordinary general question','attachments':'[]'}]
    assert chat._generate_chat_reply(conn,'t','c')[0] == 'Offline test response.'


def test_receipt_capacity_stays_fail_closed_and_logs_only_counts(monkeypatch):
    from contextlib import contextmanager
    from app.deps import ApiError
    monkeypatch.setenv('A30_PILOT_RECEIPT_MODE','active')
    monkeypatch.setattr(ledger,'owner_allows',lambda *_: True)
    monkeypatch.setattr(ledger,'_config',lambda: (7,'fixture','8',bytes(32)))
    log_event = Mock()
    monkeypatch.setattr(ledger,'log_event',log_event)
    conn = Mock(dialect='postgresql')
    conn.execute.return_value.fetchone.side_effect = [{'id':'test'}, None, {'n':2048}]
    conn.execute.return_value.rowcount = 0
    @contextmanager
    def db_session(*args, **kwargs):
        yield conn
    monkeypatch.setattr(ledger,'db_session',db_session)
    with pytest.raises(ApiError) as error:
        ledger.transition({'update_id':1},'fixture','receive')
    assert error.value.status_code == 503
    assert not any('INSERT INTO' in c.args[0] or 'DELETE FROM' in c.args[0] for c in conn.execute.call_args_list)
    assert any("phase = 'complete'" in c.args[0] for c in conn.execute.call_args_list)
    log_event.assert_called_once_with('telegram.pilot_receipt_capacity',state='full',remaining=0)


@pytest.mark.parametrize('target', ['container', 'vercel'])
@pytest.mark.parametrize('mode', [None, 'invalid-fixture'])
def test_pilot_entrypoint_requires_explicit_mode_before_app_import(monkeypatch, target, mode):
    if mode is None:
        monkeypatch.delenv('A30_PILOT_RECEIPT_MODE', raising=False)
    else:
        monkeypatch.setenv('A30_PILOT_RECEIPT_MODE', mode)
    monkeypatch.setitem(sys.modules,'app.main',None)
    with pytest.raises(RuntimeError, match='explicitly to active or safe_stop'):
        if target == 'container':
            create_app()
        else:
            monkeypatch.delitem(sys.modules,'pilot_vercel',raising=False)
            importlib.import_module('pilot_vercel')


def test_legacy_pilot_compose_uses_exact_guarded_container_without_worker():
    import yaml
    spec = yaml.safe_load((ROOT/'infra/containers/docker-compose.pilot.yml').read_text())
    services = spec['services']
    assert set(services) == {'postgres','redis','migrate','api'}
    api, migrate = services['api'], services['migrate']
    assert api['build']['dockerfile'] == migrate['build']['dockerfile'] == 'Dockerfile'
    assert api['command'][:5] == ['uvicorn','pilot_ingress:create_app','--factory','--lifespan','on']
    assert migrate['command'] == ['alembic','-c','migrations/alembic.ini','upgrade','head']
    assert api['depends_on']['migrate']['condition'] == 'service_completed_successfully'
    assert api['ports'] == ['127.0.0.1:18080:8000']
    assert api['environment']['A30_PILOT_RECEIPT_MODE'].startswith('${PILOT_RECEIPT_MODE:?')
    assert migrate['networks'] == ['data'] and spec['networks']['data']['internal'] is True
    assert all('ports' not in services[name] for name in ('postgres','redis','migrate'))
    assert 'PILOT_PG_OWNER_PASSWORD' in migrate['environment']['DATABASE_URL']
    assert 'PILOT_PG_OWNER_PASSWORD' not in api['environment']['DATABASE_URL']
    assert 'PILOT_PG_APP_PASSWORD' in api['environment']['DATABASE_URL']



def test_unstarted_pilot_latch_never_calls_wrapped_http(monkeypatch):
    app = FastAPI()
    calls = []
    monkeypatch.setenv('A30_PILOT_RECEIPT_MODE', 'safe_stop')
    monkeypatch.setitem(sys.modules, 'app.main', SimpleNamespace(app=app))
    monkeypatch.setattr(ledger, 'require_receipt_schema', lambda: None)
    @app.get('/api/v1/readyz')
    async def fixture_readiness():
        calls.append(True)
        return {'ready': True}
    application = create_app()
    # A TestClient not used as a context manager does not send lifespan events.
    assert TestClient(application).get('/api/v1/readyz').status_code == 503
    assert not calls
    with TestClient(application) as started:
        assert started.get('/api/v1/readyz').status_code == 200
    assert TestClient(application).get('/api/v1/readyz').status_code == 503
    assert calls == [True]


@pytest.mark.asyncio
@pytest.mark.parametrize("ack_fails", [False, True])
async def test_pilot_stays_closed_until_lifespan_ack_and_closes_on_shutdown(monkeypatch, ack_fails):
    from contextlib import asynccontextmanager

    import httpx

    app = FastAPI()
    calls = []
    lifecycle = []
    monkeypatch.setenv('A30_PILOT_RECEIPT_MODE', 'safe_stop')
    monkeypatch.setitem(sys.modules, 'app.main', SimpleNamespace(app=app))
    monkeypatch.setattr(ledger, 'require_receipt_schema', lambda: lifecycle.append('receipt-schema'))

    @asynccontextmanager
    async def fixture_life(_):
        lifecycle.append('startup-local')
        try:
            yield
        finally:
            assert (await client.get('/api/v1/readyz')).status_code == 503
            lifecycle.append('shutdown-local')

    app.router.lifespan_context = fixture_life

    @app.get('/api/v1/readyz')
    async def ready():
        calls.append('http')
        return {'ready': True}

    application = create_app()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url='http://fixture.invalid') as client:
        messages = iter(('lifespan.startup', 'lifespan.shutdown'))

        async def receive():
            message = next(messages)
            if message == 'lifespan.shutdown':
                # The prior acknowledgement has now returned to the app.
                assert (await client.get('/api/v1/readyz')).status_code == 200
            return {'type': message}

        async def send(message):
            if message['type'] == 'lifespan.startup.complete':
                assert lifecycle == ['receipt-schema', 'startup-local']
                premature = await client.get('/api/v1/readyz')
                assert premature.status_code == 503
                assert premature.headers['cache-control'] == 'no-store'
                assert not calls
                if ack_fails:
                    raise RuntimeError('synthetic server acknowledgement failed')
            elif message['type'] in {'lifespan.startup.failed', 'lifespan.shutdown.complete'}:
                assert (await client.get('/api/v1/readyz')).status_code == 503

        invocation = application({'type': 'lifespan', 'asgi': {'version': '3.0'}, 'state': {}}, receive, send)
        if ack_fails:
            with pytest.raises(RuntimeError, match='synthetic server acknowledgement failed'):
                await invocation
        else:
            await invocation
        assert (await client.get('/api/v1/readyz')).status_code == 503
    assert calls == ([] if ack_fails else ['http'])
    assert lifecycle == ['receipt-schema', 'startup-local', 'shutdown-local']


@pytest.mark.asyncio
@pytest.mark.parametrize('exit_kind', ['receive_error', 'cancel'])
async def test_pilot_is_closed_during_abnormal_lifespan_teardown(monkeypatch, exit_kind):
    import asyncio
    from contextlib import asynccontextmanager

    import httpx

    app = FastAPI()
    calls = []
    teardown = []
    waiting = asyncio.Event()
    fail_receive = asyncio.Event()
    sent = []
    monkeypatch.setenv('A30_PILOT_RECEIPT_MODE', 'safe_stop')
    monkeypatch.setitem(sys.modules, 'app.main', SimpleNamespace(app=app))
    monkeypatch.setattr(ledger, 'require_receipt_schema', lambda: None)

    @asynccontextmanager
    async def fixture_life(instance):
        try:
            yield
        finally:
            # Sample at teardown entry, before the outer lifespan call unwinds.
            latch_at_entry = instance.state.rex_startup_ready
            response = await client.get('/api/v1/readyz')
            teardown.append((latch_at_entry, response))

    app.router.lifespan_context = fixture_life

    @app.get('/api/v1/readyz')
    async def ready():
        calls.append('http')
        return {'ready': True}

    application = create_app()

    async def receive():
        if not sent:
            return {'type': 'lifespan.startup'}
        waiting.set()
        await fail_receive.wait()
        raise RuntimeError('synthetic lifespan receive failure')

    async def send(message):
        sent.append(message['type'])

    scope = {'type': 'lifespan', 'asgi': {'version': '3.0'}, 'state': {}}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url='http://fixture.invalid') as client:
        lifespan = asyncio.create_task(application(scope, receive, send))
        try:
            await asyncio.wait_for(waiting.wait(), timeout=5)
            assert sent == ['lifespan.startup.complete']
            assert app.state.rex_startup_ready is True
            assert (await client.get('/api/v1/readyz')).status_code == 200

            if exit_kind == 'cancel':
                lifespan.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(lifespan, timeout=5)
            else:
                fail_receive.set()
                with pytest.raises(RuntimeError, match='synthetic lifespan receive failure'):
                    await asyncio.wait_for(lifespan, timeout=5)
        finally:
            if not lifespan.done():
                lifespan.cancel()
            await asyncio.gather(lifespan, return_exceptions=True)

        assert len(teardown) == 1
        latch_at_entry, response = teardown[0]
        assert response.status_code == 503
        assert response.headers['cache-control'] == 'no-store'
        assert latch_at_entry is False
        assert app.state.rex_startup_ready is False
        assert calls == ['http']


def test_direct_shared_app_keeps_general_api_lifespan(tmp_path, pytestconfig):
    """A fresh app.main:app launch is the general API, not a Rex entrypoint."""
    env = {
        'APP_ENV': 'test',
        'A30_EMBEDDED_WORKER': 'false',
        'HOME': str(tmp_path),
        'DATABASE_URL': 'sqlite:///' + str(tmp_path / 'general-api.db'),
        'PYTHONPATH': os.pathsep.join((*[str(path) for path in pytestconfig.getini('pythonpath')], os.environ.get('PYTHONPATH', ''))),
    }
    program = """
import sys
from unittest.mock import Mock

from fastapi.testclient import TestClient
from app import telegram_pilot_pg

assert 'app.main' not in sys.modules
probe = Mock(side_effect=AssertionError('general API ran the Rex receipt schema probe'))
telegram_pilot_pg.require_receipt_schema = probe
from app.main import app

assert all(m.cls.__name__ != 'PilotStartupGate' for m in app.user_middleware)
assert not getattr(app.state, 'rex_pilot_installed', False)
assert not hasattr(app.state, 'rex_startup_ready')
# As with a server that skips lifespan, this client only dispatches HTTP.
unstarted = TestClient(app)
try:
    response = unstarted.get('/api/v1/livez')
    assert response.status_code == 200 and response.json()['data']['status'] == 'alive'
finally:
    unstarted.close()

# Normal shared API startup must also succeed without Rex configuration or PostgreSQL.
with TestClient(app) as started:
    response = started.get('/api/v1/readyz')
    assert response.status_code == 200 and response.json()['data']['db'] == 'ok'
probe.assert_not_called()
"""
    run = subprocess.run([sys.executable, '-c', program], cwd=ROOT, env=env,
                         capture_output=True, text=True, timeout=25)
    assert run.returncode == 0, (run.stdout + run.stderr)[-6000:]
