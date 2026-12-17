"""Read-only Web fixture for a dedicated, protected Vercel Preview.

There is no general app, model, worker, sign-in or Telegram in this package.
Platform protection is a separate prerequisite; the origin check is not auth.
"""
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
import os
import re

from fastapi import FastAPI, Request, Response
import psycopg
from psycopg.conninfo import conninfo_to_dict

from pilot_rehearsal_assets import ASSETS, HTML
from pilot_startup import PilotStartupGate

_ROLE = 'rex_rehearsal_reader'
_REVISION = '0057_tg_receipt_retention'
SYNTHETIC_TENANTS = ('00000000-0000-4000-8000-0000000000a1', '00000000-0000-4000-8000-0000000000b2')
_VERCEL_HOST = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.vercel\.app\Z')
_NEON_HOST = re.compile(r'ep-[a-z0-9-]+(?:\.[a-z0-9-]+)*\.neon\.tech\Z')
_DATABASE = re.compile(r'rex_rehearsal_[a-z0-9_]{1,45}\Z')
_FORBIDDEN_SETTINGS = (
    'OPENAI_API_KEY', 'GEMINI_API_KEY', 'TELEGRAM_BOT_TOKEN', 'TELEGRAM_WEBHOOK_SECRET',
    'A30_PILOT_RECEIPT_KEY', 'A30_PILOT_TELEGRAM_OWNER_ID', 'A30_PILOT_TELEGRAM_TENANT_SLUG',
    'POSTHOG_PROJECT_TOKEN',
)
_SAFE_PATHS = frozenset({'/', '/index.html', '/api/v1/readyz', *ASSETS})
_CSP = b"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'none'; worker-src 'none'; frame-ancestors 'none'"


@dataclass(frozen=True)
class Config:
    host: str
    database_host: str
    database_name: str
    password: str = field(repr=False)


def _settings() -> Config:
    if not (os.getenv('A30_REX_WEB_REHEARSAL') == '1'
            and os.getenv('APP_ENV') == 'staging'
            and os.getenv('VERCEL_ENV') == 'preview'
            and os.getenv('VERCEL_TARGET_ENV') == 'preview'
            and os.getenv('MODEL_PROVIDER') == 'disabled'
            and os.getenv('A30_PILOT_RECEIPT_MODE') == 'safe_stop'):
        raise RuntimeError('The read-only Rex rehearsal requires the explicit staging and Vercel Preview profile')
    if any(os.getenv(name, '').strip() for name in _FORBIDDEN_SETTINGS):
        raise RuntimeError('Model, Telegram and analytics settings are prohibited in the Rex rehearsal')
    if any(name.startswith('PG') and value for name, value in os.environ.items()):
        raise RuntimeError('Ambient libpq settings are prohibited in the Rex rehearsal')
    host = os.getenv('VERCEL_URL', '')
    db_host = os.getenv('A30_REX_REHEARSAL_DB_HOST', '')
    db_name = os.getenv('A30_REX_REHEARSAL_DB_NAME', '')
    if not (_VERCEL_HOST.fullmatch(host) and _NEON_HOST.fullmatch(db_host)
            and '-pooler' not in db_host.split('.', 1)[0] and _DATABASE.fullmatch(db_name)):
        raise RuntimeError('Pin the generated Vercel origin and the direct isolated Neon rehearsal database')
    try:
        url = os.environ['DATABASE_URL']
        if not url.startswith(('postgresql://', 'postgres://')):
            raise ValueError
        bits = conninfo_to_dict(url)
        if (set(bits) - {'host', 'port', 'dbname', 'user', 'password', 'sslmode', 'channel_binding'}
                or bits.get('host') != db_host or bits.get('dbname') != db_name or bits.get('user') != _ROLE
                or bits.get('port', '5432') != '5432' or not bits.get('password')):
            raise ValueError
    except (KeyError, ValueError, psycopg.Error):
        raise RuntimeError('Use the pinned database with the dedicated, direct rehearsal login') from None
    return Config(host, db_host, db_name, bits['password'])


def _verify_read_only_database(conn, name: str) -> None:
    conn.execute('SET TRANSACTION READ ONLY')
    conn.execute("SET LOCAL statement_timeout = '2s'")
    result = conn.execute('''
        SELECT current_database(), current_user, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb,
               EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members m WHERE m.member = role.oid)
        FROM pg_catalog.pg_roles role WHERE rolname = current_user
    ''').fetchone()
    if result != (name, _ROLE, False, False, False, False, False):
        raise RuntimeError('Rehearsal database identity or exact role membership did not match')
    permissions = conn.execute('''
        SELECT relname, pg_has_role(current_user, relowner, 'MEMBER'),
               has_any_column_privilege(oid, 'INSERT'), has_any_column_privilege(oid, 'UPDATE'),
               has_table_privilege(oid, 'DELETE'), has_table_privilege(oid, 'TRUNCATE'),
               has_any_column_privilege(oid, 'REFERENCES'), has_table_privilege(oid, 'TRIGGER'),
               has_any_column_privilege(oid, 'SELECT WITH GRANT OPTION'), has_table_privilege(oid, 'SELECT')
        FROM pg_catalog.pg_class
        WHERE oid IN ('public.alembic_version'::regclass, 'public.telegram_pilot_receipts'::regclass)
    ''').fetchall()
    if {r[0] for r in permissions} != {'alembic_version', 'telegram_pilot_receipts'} or any(any(r[1:]) for r in permissions):
        raise RuntimeError('The rehearsal login has unexpected privileges')
    readable = conn.execute('''
        SELECT c.relname, a.attname
        FROM pg_catalog.pg_class c JOIN pg_catalog.pg_attribute a ON a.attrelid = c.oid
        WHERE c.oid IN ('public.alembic_version'::regclass, 'public.telegram_pilot_receipts'::regclass)
          AND a.attnum > 0 AND NOT a.attisdropped AND has_column_privilege(c.oid, a.attnum, 'SELECT')
    ''').fetchall()
    if set(readable) != {('alembic_version', 'version_num'), ('telegram_pilot_receipts', 'tenant_id'),
                        ('telegram_pilot_receipts', 'archived_at')}:
        raise RuntimeError('Rehearsal login does not have exactly the expected readable columns')
    if conn.execute('SELECT version_num FROM public.alembic_version LIMIT 2').fetchall() != [(_REVISION,)]:
        raise RuntimeError('Rehearsal schema version did not match')
    if conn.execute('''
        SELECT relrowsecurity, relforcerowsecurity FROM pg_catalog.pg_class
        WHERE oid = 'public.telegram_pilot_receipts'::regclass
    ''').fetchone() != (True, True):
        raise RuntimeError('Forced rehearsal RLS is missing')
    policies = conn.execute('''
        SELECT polname, polcmd, polroles = ARRAY[0::oid], polqual IS NOT NULL, polwithcheck IS NOT NULL
        FROM pg_catalog.pg_policy WHERE polrelid = 'public.telegram_pilot_receipts'::regclass
    ''').fetchall()
    if policies != [('telegram_pilot_tenant', '*', True, True, True)]:
        raise RuntimeError('Rehearsal tenant policy metadata did not match')
    contexts = [('', []), *((tenant, [(tenant, True)]) for tenant in SYNTHETIC_TENANTS), ('', [])]
    for tenant, expected in contexts:
        conn.execute("SELECT pg_catalog.set_config('app.tenant_id', %s, true)", (tenant,))
        visible = conn.execute('''
            SELECT tenant_id::text, archived_at IS NOT NULL FROM public.telegram_pilot_receipts
            ORDER BY tenant_id LIMIT 3
        ''').fetchall()
        if visible != expected:
            raise RuntimeError('Synthetic rehearsal tenant visibility did not match')


def _probe_database(cfg: Config) -> None:
    try:
        with psycopg.connect(host=cfg.database_host, port=5432, dbname=cfg.database_name, user=_ROLE,
                             password=cfg.password, sslmode='verify-full', sslrootcert='system',
                             channel_binding='require', gssencmode='disable', connect_timeout=3) as conn:
            _verify_read_only_database(conn, cfg.database_name)
    except (RuntimeError, psycopg.Error):
        raise RuntimeError('Rex rehearsal database verification failed; check TLS, identity, schema, privileges and synthetic RLS') from None


class RehearsalScope:
    def __init__(self, app, host: str):
        self.app = app
        self.host = host.encode('ascii')

    async def __call__(self, scope, receive, send):
        kind = scope['type']
        if kind == 'websocket':
            return await send({'type': 'websocket.close', 'code': 1008})
        if kind != 'http':
            return await self.app(scope, receive, send)
        path = scope.get('path', '')
        hosts = [v.lower() for k, v in scope.get('headers', ()) if k.lower() == b'host']
        if hosts != [self.host] or scope.get('method') not in {'GET', 'HEAD'} or path not in _SAFE_PATHS:
            await send({'type': 'http.response.start', 'status': 403,
                        'headers': [(b'cache-control', b'no-store'), (b'content-length', b'0')]})
            return await send({'type': 'http.response.body', 'body': b''})

        async def no_store(message):
            if message['type'] == 'http.response.start':
                headers = [(k, v) for k, v in message['headers'] if k.lower() not in {b'cache-control', b'content-security-policy'}]
                message = {**message, 'headers': [*headers, (b'cache-control', b'no-store'), (b'content-security-policy', _CSP)]}
            await send(message)

        return await self.app(scope, receive, no_store)


def _asset_endpoint(body: bytes, media_type: str):
    async def handler(request: Request):
        return Response(body if request.method == 'GET' else b'', media_type=media_type,
                        headers={'Content-Length': str(len(body))})
    return handler


def create_rehearsal_app() -> FastAPI:
    cfg = _settings()

    @asynccontextmanager
    async def lifespan(_):
        _probe_database(cfg)
        yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.api_route('/api/v1/readyz', methods=['GET', 'HEAD'])
    async def readyz():
        return {'data': {'startup': 'complete', 'profile': 'rex-web-rehearsal'}}

    for path in ('/', '/index.html', *ASSETS):
        body, mime = ASSETS.get(path, (HTML, 'text/html'))
        app.add_api_route(path, _asset_endpoint(body, mime), methods=['GET', 'HEAD'])

    app.add_middleware(RehearsalScope, host=cfg.host)
    app.add_middleware(PilotStartupGate, state=app.state)
    return app
