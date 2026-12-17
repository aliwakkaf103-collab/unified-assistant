#!/usr/bin/env python3
"""Check an isolated, standalone Vercel build of the inert Rex fixture locally."""
import argparse
import base64
import hashlib
from importlib import metadata
from itertools import zip_longest
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.parse import urlunsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pilot_rehearsal_assets import ASSETS  # noqa: E402

HOST = 'rex-adapter-fixture.vercel.app'
DB_HOST = 'ep-adapter-fixture.rehearsal.invalid.neon.tech'
DB_NAME = 'rex_rehearsal_adapter_fixture'
DB_ROLE = 'rex_rehearsal_reader'
CLI_VERSION = '69.4.0'
PYTHON_BUILDER_VERSION = '42.0.2'
ADAPTER_VERSION = '0.26.2'
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'none'; worker-src 'none'; frame-ancestors 'none'"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f'Duplicate key in generated output: {key}')
        result[key] = value
    return result


def verify_output(out):
    function = out / 'functions' / 'fastapi.func'
    require(function.is_dir(), 'The standalone Python FastAPI function is missing')
    require({p.name for p in (out / 'functions').iterdir()} == {'fastapi.func'},
            'Unexpected function in the isolated output')
    runtime = json.loads((function / '.vc-config.json').read_text())
    require(runtime.get('runtime') == 'python3.12', 'Unexpected Python function runtime')
    require(runtime.get('handler') == 'vc__handler__python.vc_handler', 'Unexpected Python function handler')
    for name in ('pilot_rehearsal_vercel.py', 'pilot_rehearsal.py', 'pilot_rehearsal_assets.py', 'pilot_startup.py'):
        file = function / name
        require(file.is_file() and hashlib.sha256(file.read_bytes()).digest() ==
                hashlib.sha256((ROOT / name).read_bytes()).digest(), f'Built source mismatch: {name}')
    require((function / '_vendor/vercel_runtime/vc_init.py').is_file(), 'Build output must inline the vendor adapter')
    trampoline = (function / 'vc__handler__python.py').read_text()
    require('"__VC_HANDLER_MODULE_NAME": "pilot_rehearsal_vercel"' in trampoline and
            '"__VC_HANDLER_VARIABLE_NAME": "app"' in trampoline, 'Incorrect generated entrypoint')
    distribution = metadata.Distribution.at(function / f'_vendor/vercel_runtime-{ADAPTER_VERSION}.dist-info')
    require(distribution.metadata['Name'] == 'vercel-runtime' and distribution.version == ADAPTER_VERSION,
            'Unexpected embedded Vercel adapter version')
    builds = json.loads((out / 'builds.json').read_text())
    require(builds['cliVersion'] == CLI_VERSION and builds['target'] == 'preview', 'Unreviewed CLI or target')
    require([b.get('use') for b in builds['builds']] == ['@vercel/static', '@vercel/python'],
            'Unexpected builders in standalone output')
    builder = builds['builds'][1]
    require(f'@vercel+python@{PYTHON_BUILDER_VERSION}/' in builder.get('requirePath', '') and
            builder.get('config', {}).get('framework') == 'fastapi', 'Unreviewed FastAPI builder')
    output_config = json.loads((out / 'config.json').read_text(), object_pairs_hook=unique_object)
    require(set(output_config) == {'version', 'routes', 'crons', 'daemons'} and output_config['version'] == 3 and
            not output_config['crons'] and not output_config['daemons'], 'Unexpected output overrides or services')
    rules = output_config['routes']
    static = out / 'static'
    require({'/' + str(p.relative_to(static)) for p in static.rglob('*') if p.is_file()} == set(ASSETS),
            'Built static inventory differs from the approved assets')
    for path, (body, _) in ASSETS.items():
        require((static / path.lstrip('/')).read_bytes() == body, f'Unexpected built bytes for {path}')
    verify_routes(rules)
    return function


def expected_routes():
    expected = []
    for path, (_, media_type) in sorted(ASSETS.items()):
        # Exact literal header rules run before routing; no duplicate or later conflicting rules.
        literal = '^' + path.replace('.', r'\.') + '$'
        expected.append({'src': literal, 'continue': True, 'headers': {
            'Cache-Control': 'no-store', 'CDN-Cache-Control': 'no-store', 'Vercel-CDN-Cache-Control': 'no-store',
            'Content-Security-Policy': CSP, 'X-Content-Type-Options': 'nosniff',
            'X-Robots-Tag': 'noindex, nofollow', 'Content-Type': media_type + '; charset=utf-8',
        }})
    # The reviewed builder's filesystem output owns the literal asset paths. No initial rule rewrites
    # them. The sole catch-all is unconditional in the rewrite phase and preserves the original URL.
    expected.extend([
        {'handle': 'error'}, {'status': 404, 'src': '^(?!/api).*$', 'dest': '/404.html'},
        {'handle': 'rewrite'}, {'src': '/(.*)', 'dest': '/fastapi',
                                'transforms': [{'type': 'request.path', 'op': 'set', 'args': '/$1'}]},
    ])
    return expected


def verify_routes(routes):
    require(isinstance(routes, list), 'Expected an ordered generated routes list')
    for index, (seen, expected) in enumerate(zip_longest(routes, expected_routes())):
        require(seen == expected, f'Route rule {index} changes the pinned route or static header contract')



def exercise_adapter(function, mode):
    os.chdir(function)
    sys.path.insert(0, str(function))
    sys.path.insert(1, str(function / '_vendor'))

    def offline(event, args):
        if event == 'socket.connect':
            endpoint = args[1]
            if not (isinstance(endpoint, tuple) and endpoint[0] == '127.0.0.1'):
                raise AssertionError('Non-loopback socket blocked in offline adapter check')
        elif event == 'socket.getaddrinfo' and args[0] not in ('127.0.0.1', 'localhost', None):
            raise AssertionError('Non-loopback lookup blocked in offline adapter check')

    sys.addaudithook(offline)
    import psycopg
    import pilot_rehearsal as rehearsal

    from vercel_runtime._vendor import uvicorn

    calls, startup, configurations = [], [], []
    synthetic_refusal = 'Deliberate inert Rex adapter startup refusal'
    original_lifespan = rehearsal.PilotStartupGate._run_lifespan

    async def observe_lifespan(self, scope, receive, send):
        async def record(message):
            if message['type'].startswith('lifespan.startup.'):
                startup.append((message['type'], message.get('message', '')))
            await send(message)
        return await original_lifespan(self, scope, receive, record)

    rehearsal.PilotStartupGate._run_lifespan = observe_lifespan

    def fixture_probe(cfg):
        calls.append(cfg.database_name)
        require(cfg.host == HOST and cfg.database_host == DB_HOST and cfg.database_name == DB_NAME,
                'Not the exact inert adapter fixture')
        if mode == 'failed-lifespan':
            raise RuntimeError(synthetic_refusal)

    def no_database(*_args, **_kwargs):
        raise AssertionError('No real database should be contacted')

    psycopg.connect = no_database
    rehearsal._probe_database = fixture_probe
    original_config = uvicorn.Config

    def inspect_config(*args, **kwargs):
        require(kwargs.get('lifespan') == 'auto', 'Adapter did not select the reviewed Uvicorn branch')
        if mode == 'skip-lifespan':
            kwargs['lifespan'] = 'off'
        config = original_config(*args, **kwargs)
        configurations.append(config.lifespan)
        return config

    uvicorn.Config = inspect_config
    socket.setdefaulttimeout(0.5)
    require('VERCEL_IPC_PATH' not in os.environ, 'Expected the pinned non-IPC adapter branch')
    from vc__handler__python import vc_handler
    from vercel_runtime import vc_init
    require(configurations == ['off' if mode == 'skip-lifespan' else 'auto'] and
            vc_handler is vc_init.vc_handler and vc_init.server_thread is not None,
            'Could not prove the pinned adapter selected the intended lifespan setting')

    def request(path, host=HOST):
        payload = {'method': 'GET', 'path': path, 'headers': {'Host': host}}
        for i in range(30):
            try:
                response = vc_handler({'body': json.dumps(payload)}, None)
                if mode != 'normal' or response['statusCode'] != 503 or i == 29:
                    return response
            except (ConnectionError, OSError):
                if i == 29:
                    raise
            time.sleep(0.05)
        raise AssertionError('Local adapter did not respond')

    def decode(response):
        encoding = response.get('encoding')
        require(encoding in (None, 'base64'), 'Unrecognized adapter response body format')
        body = response['body']
        return json.loads(base64.b64decode(body, validate=True) if encoding == 'base64' else body)

    def headers(response):
        return {k.lower(): v[0] if isinstance(v, list) and len(v) == 1 else v
                for k, v in response['headers'].items()}

    if mode == 'failed-lifespan':
        vc_init.server_thread.join(timeout=3)
        require(calls == [DB_NAME] and len(startup) == 1 and startup[0][0] == 'lifespan.startup.failed' and
                synthetic_refusal in startup[0][1], 'Did not observe the exact injected startup failure')
        try:
            failed = vc_handler({'body': json.dumps({'method': 'GET', 'path': '/api/v1/readyz',
                                                    'headers': {'Host': HOST}})}, None)
        except (ConnectionRefusedError, TimeoutError):
            require(not vc_init.server_thread.is_alive(), 'The failed adapter server did not stop')
        else:
            require(failed['statusCode'] == 503 and headers(failed).get('cache-control') == 'no-store' and
                    decode(failed)['error']['code'] == 'PILOT_NOT_READY', 'Failed lifespan must stay guarded')
        return
    ready = request('/api/v1/readyz')
    expected_status = 200 if mode == 'normal' else 503
    require(ready['statusCode'] == expected_status and headers(ready).get('cache-control') == 'no-store',
            f'Unexpected readiness response for {mode}: {ready["statusCode"]}')
    if mode == 'normal':
        require(calls == [DB_NAME] and startup == [('lifespan.startup.complete', '')] and decode(ready) ==
                {'data': {'startup': 'complete', 'profile': 'rex-web-rehearsal'}}, 'Lifespan did not admit this request')
        require(request('/')['statusCode'] == 200 and request('/', 'wrong-adapter-fixture.vercel.app')['statusCode'] == 403,
                'Dedicated ASGI origin contract failed through the adapter')
    else:
        require(not calls and not startup and decode(ready)['error']['code'] == 'PILOT_NOT_READY',
                'Skipped lifespan must never probe the database or become ready')
    require(not {'pilot_vercel', 'pilot_ingress', 'app.main'}.intersection(sys.modules),
            'Unexpected ordinary Rex module in the adapter')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='Vercel --standalone build output directory')
    parser.add_argument('--fixture-child', choices=('normal', 'skip-lifespan', 'failed-lifespan'), help=argparse.SUPPRESS)
    args = parser.parse_args()
    function = verify_output(args.output.resolve())
    if args.fixture_child:
        exercise_adapter(function, args.fixture_child)
        return
    # Intentionally use a closed synthetic env for this subprocess, not host/service credentials.
    env = {key: os.environ[key] for key in ('PATH', 'LANG', 'LC_ALL') if key in os.environ}
    env.update(APP_ENV='staging', VERCEL_ENV='preview', VERCEL_TARGET_ENV='preview', VERCEL_URL=HOST,
               A30_REX_WEB_REHEARSAL='1', MODEL_PROVIDER='disabled', A30_PILOT_RECEIPT_MODE='safe_stop',
               A30_REX_REHEARSAL_DB_HOST=DB_HOST, A30_REX_REHEARSAL_DB_NAME=DB_NAME,
               DATABASE_URL=urlunsplit(('postgresql', f'{DB_ROLE}:local-synthetic-nonsecret@{DB_HOST}',
                                        '/' + DB_NAME, '', '')))
    for mode in ('normal', 'skip-lifespan', 'failed-lifespan'):
        subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()), str(args.output.resolve()),
                        '--fixture-child', mode], env=env, check=True, timeout=20)
        print(f'Vercel offline adapter passed: {mode}')
    print('Exact Python function, catch-all route, static bytes and edge headers verified locally.')


if __name__ == '__main__':
    main()
