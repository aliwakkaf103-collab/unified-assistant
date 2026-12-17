"""Opt-in real PostgreSQL invariants, with a private, throwaway Unix socket only."""
import importlib
import os
import stat
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

import pytest
import psycopg
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.operations import Operations
from psycopg import sql
from sqlalchemy import create_engine

from app import telegram_pilot_pg as ledger
from app import telegram_channel as telegram
from app.db import db_session
from app.deps import ApiError


def fixture_socket():
    socket = os.getenv('REX_RECEIPT_TEST_SOCKET')
    if not socket:
        pytest.skip('start isolated PostgreSQL with a private socket, then set REX_RECEIPT_TEST_SOCKET')
    path = Path(socket).resolve()
    assert path.is_relative_to('/tmp') and path.stat().st_uid == os.getuid()
    assert stat.S_IMODE(path.stat().st_mode) == 0o700
    assert (path / '.s.PGSQL.55481').is_socket()
    return path


@pytest.fixture
def pg(monkeypatch):
    path = fixture_socket()
    db = 'receipt_test_' + uuid4().hex
    tenant, other = uuid4(), uuid4()
    address = f'host={quote(str(path), safe="")}&port=55481'
    ctl = psycopg.connect('postgresql://postgres@/postgres?' + address, autocommit=True)
    try:
        ctl.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(db)))
        owner_url = f'postgresql://postgres@/{db}?{address}'
        engine = create_engine(owner_url.replace('postgresql:', 'postgresql+psycopg:',1))
        with engine.begin() as c:
            c.exec_driver_sql('CREATE TABLE tenants (id UUID PRIMARY KEY, slug TEXT NOT NULL, status TEXT NOT NULL)')
            c.exec_driver_sql('GRANT SELECT ON tenants TO rex_receipt_fixture')
            with Operations.context(MigrationContext.configure(c)):
                importlib.import_module('migrations.versions.0056_telegram_pilot_receipts').upgrade()
                c.exec_driver_sql("INSERT INTO tenants(id,slug,status) VALUES (%s,'retention-fixture','active'),(%s,'other-fixture','active')", (tenant,other))
                # Seed a row under the old schema. The upgrade must not erase it,
                # mark it retired, or modify either digest or its phase.
                c.exec_driver_sql("INSERT INTO telegram_pilot_receipts(tenant_id,receipt_key,body_digest,phase) VALUES (%s, repeat('b',64), repeat('c',64), 'pending')", (other,))
                importlib.import_module('migrations.versions.0057_telegram_pilot_receipt_retention').upgrade()
            alembic = Config('migrations/alembic.ini')
            alembic.set_main_option('path_separator', 'os')
            MigrationContext.configure(c).stamp(ScriptDirectory.from_config(alembic), '0057_tg_receipt_retention')
            c.exec_driver_sql('GRANT SELECT ON alembic_version TO ai_app_user')
        engine.dispose()
        for k,v in {'DATABASE_URL':f'postgresql://rex_receipt_fixture@/{db}?{address}',
                    'APP_ENV':'test','DB_POOL_ENABLED':'false','POSTGRES_ENFORCE_APP_ROLE':'true',
                    'A30_PILOT_TELEGRAM_OWNER_ID':'101','A30_PILOT_TELEGRAM_TENANT_SLUG':'retention-fixture',
                    'TELEGRAM_BOT_TOKEN':'102:inert-fixture','A30_PILOT_RECEIPT_KEY':'a'*64,
                    'A30_PILOT_RECEIPT_STORE':'postgres','A30_PILOT_RECEIPT_MODE':'active'}.items():
            monkeypatch.setenv(k,v)
        yield str(tenant),str(other),owner_url
    finally:
        from app.db import close_pools
        close_pools()
        ctl.execute(sql.SQL('DROP DATABASE IF EXISTS {} WITH (FORCE)').format(sql.Identifier(db)))
        ctl.close()


def event(n, text='synthetic text'):
    return {'update_id':n,'message':{'text':text,'from':{'id':101,'is_bot':False},'chat':{'id':101,'type':'private'}}}


def step(n, op, text='synthetic text'):
    return ledger.transition(event(n,text), 'retention-fixture', op)


def finish(n):
    assert [step(n,x) for x in ['receive','start','finish']] == ['pending','admitted','complete']


def counts(t):
    with db_session(tenant_id=t) as c:
        return dict(c.execute("""SELECT count(*) FILTER(WHERE archived_at IS NULL) AS active,
             count(*) FILTER(WHERE archived_at IS NOT NULL) AS archive,
             count(*) FILTER(WHERE phase='admitted') AS admitted,
             count(*) FILTER(WHERE phase='pending') AS pending FROM telegram_pilot_receipts""").fetchone())


def bulk(t, n, phase):
    with db_session(tenant_id=t) as c:
        c.execute("""INSERT INTO telegram_pilot_receipts(tenant_id,receipt_key,body_digest,phase,changed_at)
            SELECT ?, lpad(to_hex(i),64,'0'), repeat('a',64), ?, '2099-01-01T00:00:00Z'
            FROM generate_series(1,?) i""",(t,phase,n))


def test_real_cap_rotates_only_complete_and_keeps_same_receipt(pg, monkeypatch):
    tenant, other, _ = pg
    finish(1)
    assert step(2,'receive') == 'pending'
    assert step(3,'receive') == 'pending' and step(3,'start') == 'admitted'
    bulk(tenant,2045,'complete')
    bulk(other,5,'complete')
    assert counts(tenant)['active'] == 2048
    assert step(4,'receive') == 'pending'
    assert counts(tenant) == dict(active=1921, archive=128, admitted=1, pending=2)
    with db_session(tenant_id=tenant) as c:
        total = c.execute("SELECT count(*) AS n FROM telegram_pilot_receipts WHERE tenant_id = ?", (tenant,)).fetchone()["n"]
    assert total == 2049  # the old build would fail closed at its total-row cap
    assert counts(other) == dict(active=6, archive=0, admitted=0, pending=1)
    with db_session(tenant_id=other) as c:
        old = c.execute("SELECT body_digest,phase,archived_at FROM telegram_pilot_receipts WHERE receipt_key = ?", ('b'*64,)).fetchone()
    assert dict(old) == dict(body_digest='c'*64,phase='pending',archived_at=None)
    assert [step(1, op) for op in ('receive','start','finish')] == ['complete']*3
    assert step(1,'receive','different synthetic text') == 'conflict'
    assert step(2,'receive') == 'pending' and step(3,'start') == 'in_doubt'
    monkeypatch.setattr(telegram,'process_update',lambda *_:pytest.fail('completed receipt dispatched again'))
    telegram._handle_pilot_update(event(1),'retention-fixture',None)
    # A separate Python process has no in-memory Telegram dedupe from this run.
    packages = ('apps/api','apps/worker','packages/domain','packages/contracts','packages/policies',
                'packages/providers','packages/persona','packages/helpers','packages/jobs','packages/voice')
    root = Path(__file__).resolve().parents[2]
    program = """
from app.telegram_pilot_pg import transition
from app.telegram_channel import _seen_updates
assert not _seen_updates
update = {'update_id':1,'message':{'text':'synthetic text','from':{'id':101,'is_bot':False},'chat':{'id':101,'type':'private'}}}
assert transition(update,'retention-fixture','receive') == 'complete'
print('cold receipt survived a fresh process')
"""
    names = ('PATH','HOME','DATABASE_URL','APP_ENV','DB_POOL_ENABLED','POSTGRES_ENFORCE_APP_ROLE',
             'A30_PILOT_TELEGRAM_OWNER_ID','A30_PILOT_TELEGRAM_TENANT_SLUG','TELEGRAM_BOT_TOKEN','A30_PILOT_RECEIPT_KEY','A30_PILOT_RECEIPT_MODE')
    clean = {key:os.environ[key] for key in names if key in os.environ}
    local_guard = os.environ.get('PYTHONPATH','')
    clean['PYTHONPATH'] = os.pathsep.join((*[str(root / p) for p in packages], local_guard))
    run = subprocess.run([sys.executable,'-c',program],cwd=root,env=clean,timeout=12,capture_output=True,text=True)
    assert run.returncode == 0, run.stderr
    assert run.stdout.strip() == 'cold receipt survived a fresh process'


def test_private_pg_backup_preserves_receipts_and_limited_runtime(pg, monkeypatch, tmp_path):
    tenant, other, owner_url = pg
    socket = fixture_socket()
    monkeypatch.setattr(ledger, '_CAP', 3)
    finish(101)
    assert step(102, 'receive') == 'pending' and step(102, 'start') == 'admitted'
    assert step(103, 'receive') == 'pending'
    assert step(104, 'receive') == 'pending'
    assert counts(tenant) == dict(active=3, archive=1, admitted=1, pending=2)

    restored = 'receipt_restore_' + uuid4().hex
    archive = tmp_path / 'private-receipts.dump'
    address = f'host={quote(str(socket), safe="")}&port=55481'
    # These tools receive only the private synthetic fixture's socket and DB names.
    env = {key: os.environ[key] for key in ('PATH', 'LD_LIBRARY_PATH') if key in os.environ}
    args = ['--host', str(socket), '--port', '55481', '--username', 'postgres', '--no-password']
    query = ('SELECT tenant_id, receipt_key, body_digest, phase, changed_at, archived_at '
             'FROM telegram_pilot_receipts ORDER BY tenant_id, receipt_key')
    with psycopg.connect(owner_url) as source:
        expected = source.execute(query).fetchall()
        source_name = source.info.dbname
    assert source_name.startswith('receipt_test_')
    with psycopg.connect('postgresql://postgres@/postgres?' + address, autocommit=True) as ctl:
        ctl.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(restored)))
        try:
            subprocess.run(['pg_dump', *args, '--format=custom', '--file', str(archive), source_name],
                           env=env, check=True, capture_output=True, text=True, timeout=30)
            subprocess.run(['pg_restore', *args, '--exit-on-error', '--single-transaction', '--dbname',
                            restored, str(archive)], env=env, check=True, capture_output=True, text=True, timeout=30)
            with psycopg.connect(f'postgresql://postgres@/{restored}?{address}') as dest:
                assert dest.execute(query).fetchall() == expected
                assert dest.execute('SELECT version_num FROM alembic_version').fetchone() == ('0057_tg_receipt_retention',)
                assert dest.execute("SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
                                    "WHERE oid = 'telegram_pilot_receipts'::regclass").fetchone() == (True, True)
            monkeypatch.setenv('DATABASE_URL', f'postgresql://rex_receipt_fixture@/{restored}?{address}')
            with db_session(tenant_id=tenant) as c:
                assert {str(r['tenant_id']) for r in c.execute('SELECT tenant_id FROM telegram_pilot_receipts').fetchall()} == {tenant}
                assert not c.execute("SELECT has_table_privilege(current_user, 'telegram_pilot_receipts', 'DELETE') AS allowed").fetchone()['allowed']
            assert counts(other) == dict(active=1, archive=0, admitted=0, pending=1)
            assert step(101, 'receive') == 'complete'
            assert step(102, 'start') == 'in_doubt'
            assert step(103, 'receive') == 'pending'
        finally:
            ctl.execute(sql.SQL('DROP DATABASE IF EXISTS {} WITH (FORCE)').format(sql.Identifier(restored)))
            archive.unlink(missing_ok=True)


def test_full_indeterminate_has_no_rotation_or_admission(pg,monkeypatch):
    tenant, _, _ = pg
    monkeypatch.setattr(ledger,'_CAP',3)
    assert step(1,'receive') == 'pending' and step(1,'start') == 'admitted'
    bulk(tenant,2,'pending')
    with pytest.raises(ApiError) as error:
        step(2,'receive')
    assert error.value.status_code == 503
    assert counts(tenant) == dict(active=3,archive=0,admitted=1,pending=2)


def test_concurrent_admissions_rotate_and_dispatch_at_most_once(pg,monkeypatch):
    tenant, _, _ = pg
    monkeypatch.setattr(ledger,'_CAP',3)
    bulk(tenant,3,'complete')
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(lambda _:step(2,'receive'),range(4))) == ['pending']*4
        starts = list(pool.map(lambda _:step(2,'start'),range(4)))
    assert sorted(starts) == ['admitted','in_doubt','in_doubt','in_doubt']
    assert counts(tenant) == dict(active=1,archive=3,admitted=1,pending=0)


def test_rotation_rolls_back_with_refused_new_receipt(pg,monkeypatch):
    tenant,_,owner_url = pg
    monkeypatch.setattr(ledger,'_CAP',3)
    bulk(tenant,3,'complete')
    with psycopg.connect(owner_url) as c:
        c.execute("ALTER TABLE telegram_pilot_receipts ADD CONSTRAINT fixture_refuses_new CHECK (phase != 'pending') NOT VALID")
    with pytest.raises(ApiError) as error:
        step(2,'receive')
    assert error.value.status_code == 503
    assert counts(tenant) == dict(active=3,archive=0,admitted=0,pending=0)


def test_runtime_cannot_archive_pending_or_delete(pg):
    tenant, _, _ = pg
    assert step(2,'receive') == 'pending'
    with pytest.raises(psycopg.errors.CheckViolation):
        with db_session(tenant_id=tenant) as c:
            c.execute('UPDATE telegram_pilot_receipts SET archived_at = now()')
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with db_session(tenant_id=tenant) as c:
            c.execute('DELETE FROM telegram_pilot_receipts')
    assert counts(tenant) == dict(active=1,archive=0,admitted=0,pending=1)


def test_runtime_only_mutates_receipt_state_for_own_tenant(pg):
    tenant, other, _ = pg
    bulk(tenant,1,'complete')
    bulk(other,1,'complete')  # identical composite-key suffix in a different tenant
    with db_session(tenant_id=tenant) as c:
        assert c.execute('SELECT current_user AS name').fetchone()['name'] == 'ai_app_user'
        assert c.execute('SELECT count(*) AS n FROM telegram_pilot_receipts WHERE tenant_id = ?', (other,)).fetchone()['n'] == 0
        assert c.execute('UPDATE telegram_pilot_receipts SET archived_at=now() WHERE tenant_id = ?', (other,)).rowcount == 0
        for field in ('receipt_key','body_digest','tenant_id'):
            assert not c.execute('SELECT has_column_privilege(current_user, ?, ?, ?) AS allowed',('telegram_pilot_receipts',field,'UPDATE')).fetchone()['allowed']
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with db_session(tenant_id=tenant) as c:
            c.execute("INSERT INTO telegram_pilot_receipts(tenant_id,receipt_key,body_digest,phase) VALUES (?,repeat('d',64),repeat('e',64),'pending')",(other,))
    assert counts(other) == dict(active=2,archive=0,admitted=0,pending=1)


@pytest.mark.parametrize("pooled", [False, True])
def test_different_key_writers_race_on_last_slot_at_nondefault_isolation(pg,monkeypatch,pooled):
    tenant, _, _ = pg
    monkeypatch.setattr(ledger,'_CAP',3)
    monkeypatch.setenv('PGOPTIONS','-c default_transaction_isolation=repeatable\\ read')
    monkeypatch.setenv('DB_POOL_ENABLED','true' if pooled else 'false')
    monkeypatch.setenv('DB_POOL_MAX_SIZE','2')
    with db_session(tenant_id=tenant) as c:
        assert (c._pool is not None) == pooled
        assert c.execute('SHOW transaction_isolation').fetchone()['transaction_isolation'] == 'repeatable read'
    with db_session(tenant_id=tenant,postgres_read_committed=True) as c:
        assert c.execute('SHOW transaction_isolation').fetchone()['transaction_isolation'] == 'read committed'
    assert step(1,'receive') == 'pending'
    assert step(2,'receive') == 'pending'
    finish(3)
    def receive(n):
        try:
            return step(n,'receive')
        except ApiError as exc:
            return exc.status_code
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(receive,range(4,8)))
    assert results.count('pending') == 1 and results.count(503) == 3
    assert counts(tenant) == dict(active=3,archive=1,admitted=0,pending=3)


def test_full_receipt_ledger_returns_503_from_real_webhook(pg, monkeypatch):
    from fastapi import FastAPI, Request
    from fastapi.testclient import TestClient
    tenant, _, _ = pg
    monkeypatch.setattr(ledger,'_CAP',2)
    monkeypatch.setenv('A30_REX_PRIVATE_CHAT_ONLY','1')
    monkeypatch.setenv('TELEGRAM_WEBHOOK_SECRET','inert_webhook_secret_for_local_test_only')
    bulk(tenant,2,'pending')
    monkeypatch.setattr(telegram,'process_update',lambda *_: pytest.fail('full ledger dispatched an update'))
    app = FastAPI()
    @app.post('/fixture')
    async def receive(request: Request):
        return await telegram._webhook(request,'retention-fixture')
    from fastapi.responses import JSONResponse
    @app.exception_handler(ApiError)
    async def api_error(request, exc):
        return JSONResponse({'error':exc.code},status_code=exc.status_code)
    response=TestClient(app).post('/fixture',json=event(1),headers={telegram.SECRET_HEADER:'inert_webhook_secret_for_local_test_only'})
    assert response.status_code == 503
    assert counts(tenant) == dict(active=2,archive=0,admitted=0,pending=2)


@pytest.mark.parametrize('fresh', [True, False])
def test_real_alembic_version_stamp_and_migration_lock(fresh):
    """Use the repository's Alembic environment, not direct op.upgrade calls."""
    path = fixture_socket()
    address = f'host={quote(str(path),safe="")}&port=55481'
    root = Path(__file__).resolve().parents[2]
    name = 'receipt_alembic_' + uuid4().hex
    ctl = psycopg.connect('postgresql://postgres@/postgres?' + address, autocommit=True)
    try:
        ctl.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
        url = f'postgresql://postgres@/{name}?{address}'
        with psycopg.connect(url) as c:
            c.execute('CREATE EXTENSION IF NOT EXISTS vector; CREATE EXTENSION IF NOT EXISTS pgcrypto')
        env = {**{k:os.environ[k] for k in ('PATH','HOME') if k in os.environ}, 'PGHOST':str(path),'PGPORT':'55481',
               'PGOPTIONS':'-c statement_timeout=30000','DATABASE_URL':f'postgresql://postgres@/{name}',
               'POSTGRES_APP_PASSWORD':'local-only-alembic-synthetic-fixture'}
        def upgrade(revision):
            return subprocess.run([sys.executable,'-m','alembic','-c','migrations/alembic.ini','upgrade',revision],
                                  cwd=root,env=env,timeout=20,capture_output=True,text=True)
        if not fresh:
            prior = upgrade('0056_telegram_pilot_receipts')
            assert prior.returncode == 0, prior.stderr[-3500:]
            with psycopg.connect(url) as c:
                tenant = c.execute("INSERT INTO tenants(slug,name) VALUES ('lock-fixture','Fixture') RETURNING id").fetchone()[0]
                c.execute("INSERT INTO telegram_pilot_receipts(tenant_id,receipt_key,body_digest,phase) VALUES (%s,repeat('a',64),repeat('b',64),'admitted')",(tenant,))
            with psycopg.connect(url) as c:
                c.execute('LOCK TABLE telegram_pilot_receipts IN SHARE MODE')
                locked = upgrade('head')
                assert locked.returncode != 0 and 'lock timeout' in locked.stderr
                assert c.execute('SELECT version_num FROM alembic_version').fetchone()[0] == '0056_telegram_pilot_receipts'
                assert c.execute("SELECT count(*) FROM information_schema.columns WHERE table_name='telegram_pilot_receipts' AND column_name='archived_at'").fetchone()[0] == 0
        done = upgrade('head')
        assert done.returncode == 0, done.stderr[-3500:]
        with psycopg.connect(url) as c:
            assert c.execute('SELECT version_num FROM alembic_version').fetchone()[0] == '0057_tg_receipt_retention'
            assert c.execute("SELECT character_maximum_length FROM information_schema.columns WHERE table_name='alembic_version' AND column_name='version_num'").fetchone()[0] == 32
            if not fresh:
                assert c.execute('SELECT receipt_key,body_digest,phase,archived_at FROM telegram_pilot_receipts').fetchone() == ('a'*64,'b'*64,'admitted',None)
    finally:
        ctl.execute(sql.SQL('DROP DATABASE IF EXISTS {} WITH (FORCE)').format(sql.Identifier(name)))
        ctl.close()


def test_archive_aware_safe_stop_preserves_receipts_across_mode_changes(pg, monkeypatch):
    tenant, _, _ = pg
    monkeypatch.setattr(ledger,'_CAP',3)
    finish(1)
    assert step(2,'receive') == 'pending'
    assert step(3,'receive') == 'pending' and step(3,'start') == 'admitted'
    assert step(4,'receive') == 'pending'  # rotates completed event 1
    def snapshots():
        with db_session(tenant_id=tenant) as c:
            return c.execute('SELECT receipt_key, body_digest, phase, changed_at, archived_at FROM telegram_pilot_receipts ORDER BY receipt_key').fetchall()
    before = counts(tenant)
    original = snapshots()
    assert before == dict(active=3,archive=1,admitted=1,pending=2)
    monkeypatch.setenv('A30_PILOT_RECEIPT_MODE','safe_stop')
    monkeypatch.setattr(telegram,'process_update',lambda *_: pytest.fail('safe-stop dispatched an update'))
    telegram._handle_pilot_update(event(1),'retention-fixture',None)
    with pytest.raises(ApiError) as error:
        telegram._handle_pilot_update(event(1,'different synthetic text'),'retention-fixture',None)
    assert error.value.status_code == 409
    for n in (2,3,4,5):
        with pytest.raises(ApiError) as error:
            telegram._handle_pilot_update(event(n),'retention-fixture',None)
        assert error.value.status_code == 503
    for n,op in ((2,'start'),(3,'finish')):
        with pytest.raises(ApiError) as error:
            step(n,op)
        assert error.value.status_code == 503
    assert counts(tenant) == before
    for invalid in ('unknown_fixture_mode', None):
        if invalid is None:
            monkeypatch.delenv('A30_PILOT_RECEIPT_MODE')
        else:
            monkeypatch.setenv('A30_PILOT_RECEIPT_MODE',invalid)
        with pytest.raises(ApiError) as error:
            step(1,'receive')
        assert error.value.status_code == 503
    assert counts(tenant) == before
    monkeypatch.setenv('A30_PILOT_RECEIPT_MODE','active')
    assert step(1,'receive') == 'complete'
    assert step(2,'receive') == 'pending'
    assert step(3,'start') == 'in_doubt'
    assert counts(tenant) == before
    assert snapshots() == original


def test_telemetry_failure_cannot_change_admission_or_rollback(pg, monkeypatch):
    tenant,_,_ = pg
    monkeypatch.setattr(ledger,'_CAP',10)  # near-limit at nine; then full path rotates
    bulk(tenant,9,'complete')
    signals = []
    def unavailable(event, **fields):
        assert event == 'telegram.pilot_receipt_capacity'
        with db_session(tenant_id=tenant) as observer:
            got_lock=observer.execute('SELECT pg_try_advisory_xact_lock(hashtextextended(?, 0)) AS granted',('wave78-tg:'+tenant,)).fetchone()['granted']
        signals.append((fields['state'], got_lock))
        raise OSError('inert telemetry sink failure')
    monkeypatch.setattr(ledger,'log_event',unavailable)
    assert step(1,'receive') == 'pending'
    assert counts(tenant)['active'] == 10
    assert step(2,'receive') == 'pending'
    assert counts(tenant) == dict(active=2,archive=9,admitted=0,pending=2)
    monkeypatch.setattr(ledger,'_CAP',2)
    with pytest.raises(ApiError) as error:
        step(3,'receive')
    assert error.value.status_code == 503
    assert signals == [('near_limit',True),('rotated',True),('full',True)]


@pytest.mark.parametrize("mode", ["safe_stop", "active"])
def test_cold_guarded_app_lifespan_and_webhook_receipts(pg, monkeypatch, mode):
    tenant,_,_ = pg
    finish(1)
    monkeypatch.setattr(ledger,'_CAP',1)
    assert step(2,'receive') == 'pending'  # completed event 1 is now a cold row

    def exact_rows():
        with db_session(tenant_id=tenant) as c:
            return c.execute('SELECT receipt_key, body_digest, phase, changed_at, archived_at FROM telegram_pilot_receipts ORDER BY receipt_key').fetchall()
    before = exact_rows()
    packages = ('apps/api','apps/worker','packages/domain','packages/contracts','packages/policies',
                'packages/providers','packages/persona','packages/helpers','packages/jobs','packages/voice')
    root = Path(__file__).resolve().parents[2]
    program = """
import os, sys
from fastapi.testclient import TestClient
from pilot_ingress import create_app
assert 'app.main' not in sys.modules
application = create_app()
from app import db, embedded_worker, telegram_channel as tg
from app import main as app_main
assert application is app_main.app and not tg._seen_updates
mode = os.environ['A30_PILOT_RECEIPT_MODE']
seen = []
startup = []
shutdown = []

real_init = app_main.init_db
real_close = app_main.close_pools

def verify_init():
    real_init()
    assert db._POOLS and not db._POOLS_FAILED
    startup.append(True)

def verify_close():
    real_close()
    assert not db._POOLS
    shutdown.append(True)

def synthetic_dispatch(update, *args, **kwargs):
    seen.append(update['update_id'])
    return 'fixture-dispatched'

tg.process_update = synthetic_dispatch
app_main.init_db = verify_init
app_main.close_pools = verify_close
path = '/api/v1/channels/telegram/webhook/retention-fixture'
headers = {tg.SECRET_HEADER:'fixture-only-guarded-webhook-token-99999'}

def update(n, text='synthetic text'):
    return {'update_id':n,'message':{'text':text,'from':{'id':101,'is_bot':False},'chat':{'id':101,'type':'private'}}}

with TestClient(application,base_url='https://rex.example.invalid') as client:
    assert startup == [True] and not shutdown
    assert not embedded_worker.enabled() and embedded_worker._thread is None
    ready = client.get('/api/v1/readyz')
    assert ready.status_code == 200 and ready.json()['data']['db'] == 'ok'
    assert client.post(path,json=update(1)).status_code == 401
    assert client.post(path,json=update(1),headers=headers).status_code == 200
    assert client.post(path,json=update(1,'different synthetic text'),headers=headers).status_code == 409
    if mode == 'safe_stop':
        assert client.post(path,json=update(2),headers=headers).status_code == 503
        assert client.post(path,json=update(3),headers=headers).status_code == 503
        assert seen == []
    else:
        assert client.post(path,json=update(2),headers=headers).status_code == 200
        assert client.post(path,json=update(2),headers=headers).status_code == 200
        assert seen == [2]
    assert client.post('/api/v1/devices/enroll',json={}).status_code == 403
assert shutdown == [True] and embedded_worker._thread is None
print('guarded full app receipts verified through lifespan: ' + mode)
"""
    names = ('PATH','HOME','DATABASE_URL','APP_ENV','DB_POOL_ENABLED','POSTGRES_ENFORCE_APP_ROLE',
             'A30_PILOT_TELEGRAM_OWNER_ID','A30_PILOT_TELEGRAM_TENANT_SLUG','TELEGRAM_BOT_TOKEN','A30_PILOT_RECEIPT_KEY','A30_PILOT_RECEIPT_MODE')
    env = {key:os.environ[key] for key in names if key in os.environ}
    env['PYTHONPATH'] = os.pathsep.join((*[str(root / p) for p in packages], str(root), os.environ.get('PYTHONPATH','')))
    env.update(A30_PILOT_RECEIPT_MODE=mode,APP_ENV='production',MODEL_PROVIDER='gemini',
               DB_POOL_ENABLED='true',DB_POOL_MIN_SIZE='1',DB_POOL_MAX_SIZE='2',
               APP_SECRET_KEY='synthetic-local-startup-fixture-not-a-credential',
               GEMINI_API_KEY='inert-fixture-never-used-for-generation',
               CORS_ALLOWED_ORIGINS='https://rex.example.invalid',
               TELEGRAM_WEBHOOK_SECRET='fixture-only-guarded-webhook-token-99999')
    run = subprocess.run([sys.executable,'-c',program],cwd=root,env=env,capture_output=True,text=True,timeout=18)
    assert run.returncode == 0, run.stderr[-4400:]
    assert run.stdout.strip() == 'guarded full app receipts verified through lifespan: ' + mode
    after = exact_rows()
    if mode == 'safe_stop':
        assert after == before
    else:
        assert len(after) == len(before) == 2
        for prev, now in zip(before,after,strict=True):
            if prev['phase'] == 'complete':
                assert now == prev
            else:
                assert (now['receipt_key'],now['body_digest'],now['archived_at']) == (prev['receipt_key'],prev['body_digest'],None)
                assert now['phase'] == 'complete' and now['changed_at'] > prev['changed_at']

@pytest.mark.parametrize('mode', ['active', 'safe_stop'])
@pytest.mark.parametrize('case', ['stale', 'multihead', 'missing_column', 'missing_select', 'ready', 'startup_failed'])
def test_cold_guarded_startup_gate(pg, tmp_path, mode, case):
    _, _, owner_url = pg
    runtime_url = os.environ['DATABASE_URL']
    with psycopg.connect(owner_url) as owner:
        if case == 'stale':
            owner.execute("UPDATE alembic_version SET version_num = '0056_telegram_pilot_receipts'")
        elif case == 'multihead':
            owner.execute("INSERT INTO alembic_version VALUES ('fixture_other_head')")
        elif case == 'missing_column':
            owner.execute('ALTER TABLE telegram_pilot_receipts DROP COLUMN archived_at')
        elif case == 'missing_select':
            # The login can read the column, but the effective receipt role cannot.
            # Leave the role's other reads intact so the one broken grant is isolated.
            owner.execute('GRANT SELECT (archived_at) ON telegram_pilot_receipts TO rex_receipt_fixture')
            owner.execute('REVOKE SELECT ON telegram_pilot_receipts FROM ai_app_user')
            owner.execute('GRANT SELECT (tenant_id, receipt_key, body_digest, phase, changed_at) '
                          'ON telegram_pilot_receipts TO ai_app_user')

    if case == 'missing_select':
        with psycopg.connect(runtime_url) as conn:
            conn.execute('SELECT archived_at FROM telegram_pilot_receipts LIMIT 0')
            conn.execute('SET LOCAL ROLE ai_app_user')
            assert conn.execute('SELECT version_num FROM alembic_version').fetchall() == [
                ('0057_tg_receipt_retention',),
            ]
            conn.execute('SELECT phase FROM telegram_pilot_receipts LIMIT 0')
            with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
                conn.execute('SELECT archived_at FROM telegram_pilot_receipts LIMIT 0')

    root = Path(__file__).resolve().parents[2]
    packages = ('apps/api', 'apps/worker', 'packages/domain', 'packages/contracts', 'packages/policies',
                'packages/providers', 'packages/persona', 'packages/helpers', 'packages/jobs', 'packages/voice')
    env = {
        'HOME': str(tmp_path),
        'PYTHONPATH': os.pathsep.join((*[str(root / p) for p in (*packages, '')], os.environ.get('PYTHONPATH', ''))),
        'DATABASE_URL': runtime_url,
        'APP_ENV': 'production',
        'APP_SECRET_KEY': 'synthetic-local-startup-fixture-not-a-credential',
        'CORS_ALLOWED_ORIGINS': 'https://rex.example.invalid',
        'MODEL_PROVIDER': 'gemini',
        'GEMINI_API_KEY': 'inert-fixture-never-used-for-generation',
        'DB_POOL_ENABLED': 'false',
        'POSTGRES_ENFORCE_APP_ROLE': 'true',
        'A30_PILOT_RECEIPT_MODE': mode,
        'A30_PILOT_TELEGRAM_OWNER_ID': '101',
        'TELEGRAM_WEBHOOK_SECRET': 'fixture-only-guarded-webhook-token-99999',
        'A30_REX_PRIVATE_CHAT_ONLY': '0',
        'A30_PILOT_RECEIPT_STORE': 'redis',
        'A30_PILOT_DURABLE_TELEGRAM': 'false',
        'A30_EMBEDDED_WORKER': 'true',
    }
    program = """
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from importlib.abc import MetaPathFinder

import psycopg
import pytest
from fastapi.testclient import TestClient
from pilot_ingress import create_app

case = sys.argv[1]
import_flags = []
flag_names = ('A30_REX_PRIVATE_CHAT_ONLY', 'A30_PILOT_RECEIPT_STORE',
              'A30_PILOT_DURABLE_TELEGRAM', 'A30_EMBEDDED_WORKER')

class ObserveAppImport(MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'app.main':
            import_flags.append(tuple(os.environ.get(name) for name in flag_names))
        return None  # let Python load the real app

assert 'app.main' not in sys.modules
observer = ObserveAppImport()
sys.meta_path.insert(0, observer)
try:
    application = create_app()
finally:
    sys.meta_path.remove(observer)
assert import_flags == [('1', 'postgres', 'true', 'false')]
from app import embedded_worker, main as app_main

base_url = 'https://rex.example.invalid'
session_path = '/api/v1/auth/session-state'
ready_paths = ('/api/v1/readyz', '/api/v1/health/ready')
startup = []
real_init = app_main.init_db
real_worker_start = embedded_worker.start


def assert_http_closed():
    # Deliberately skip lifespan here to model a host that dispatches anyway.
    client = TestClient(application, base_url=base_url)
    try:
        responses = [client.get(path) for path in (session_path, *ready_paths)]
        responses.append(client.post('/api/v1/channels/telegram/webhook/retention-fixture', json={}))
        for response in responses:
            assert response.status_code == 503, (response.request.url.path, response.status_code)
            assert response.headers['cache-control'] == 'no-store'
            assert response.headers['content-type'] == 'application/json'
            assert response.json() == {'error': {
                'code': 'PILOT_NOT_READY', 'message': 'Rex startup has not completed.',
            }}
    finally:
        client.close()


def mark_init():
    startup.append('init_db')
    real_init()


class FixtureStartupFailure(RuntimeError):
    pass


def inspect_late_startup():
    startup.append('worker_start')
    assert not embedded_worker.enabled()
    # At the last step before the original lifespan yields, another caller
    # still cannot use HTTP, even though the receipt schema check has passed.
    with ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(assert_http_closed).result(timeout=5)
    if case == 'startup_failed':
        raise FixtureStartupFailure('synthetic late startup failure')
    return real_worker_start()


app_main.init_db = mark_init
embedded_worker.start = inspect_late_startup
client = TestClient(application, base_url=base_url)
if case in ('stale', 'multihead', 'missing_column', 'missing_select'):
    gate_reason = 'Rex receipt schema is not ready; verify the reviewed migration and runtime role'
    with pytest.raises(RuntimeError) as refusal:
        with client:
            pytest.fail('invalid receipt schema or privileges allowed lifespan startup')
    assert str(refusal.value) == gate_reason
    # The gate masks diagnostics, but suppressed exception context still distinguishes
    # the deliberately broken check from an unrelated connection or config error.
    reason = refusal.value.__context__
    if case in ('stale', 'multihead'):
        assert isinstance(reason, RuntimeError)
        assert str(reason) == 'Unexpected receipt schema revision'
    elif case == 'missing_column':
        assert isinstance(reason, psycopg.errors.UndefinedColumn)
    else:
        assert isinstance(reason, psycopg.errors.InsufficientPrivilege)
    assert startup == []  # rejected before normal startup, not by a later hook
    assert_http_closed()
else:
    assert_http_closed()  # correct DB, but lifespan has not been started
    if case == 'startup_failed':
        with pytest.raises(FixtureStartupFailure, match='^synthetic late startup failure$'):
            with client:
                pytest.fail('synthetic startup failure was swallowed')
        assert_http_closed()
    else:
        with client:
            response = client.get(session_path)
            assert response.status_code == 200
            assert response.json() == {'data': {'authenticated': False}}
            for path in ready_paths:
                response = client.get(path)
                assert response.status_code == 200 and response.json()['data']['db'] == 'ok'
            assert client.post('/api/v1/devices/enroll', json={}).status_code == 403
            assert client.post('/api/v1/channels/telegram/webhook/retention-fixture', json={}).status_code == 401
        assert_http_closed()  # the latch resets on normal shutdown
    assert startup == ['init_db', 'worker_start']
"""
    run = subprocess.run([sys.executable, '-c', program, case], cwd=root, env=env,
                         capture_output=True, text=True, timeout=25)
    assert run.returncode == 0, (run.stdout + run.stderr)[-6000:]


@pytest.mark.parametrize('case', [
    'ready', 'extra_update', 'table_select', 'missing_archive_select', 'extra_sensitive_select',
    'public_extra_select', 'public_extra_update',
    'stale_revision', 'inherited_app_role', 'missing_force_rls', 'unsafe_tenant_policy', 'missing_synthetic_row',
])
def test_rehearsal_reads_only_with_the_exact_unprivileged_pg_role(pg, monkeypatch, case):
    import pilot_rehearsal as rehearsal

    _, _, owner_url = pg
    role = 'rex_rehearsal_fixture_' + uuid4().hex
    monkeypatch.setattr(rehearsal, '_ROLE', role)
    with psycopg.connect(owner_url, autocommit=True) as owner:
        name = owner.info.dbname
        for index, tenant in enumerate(rehearsal.SYNTHETIC_TENANTS):
            owner.execute("INSERT INTO tenants(id,slug,status) VALUES(%s,%s,'active')", (tenant, f'rehearsal-{index}'))
            if index == 1 and case == 'missing_synthetic_row':
                continue
            owner.execute("""INSERT INTO telegram_pilot_receipts(tenant_id, receipt_key, body_digest, phase, archived_at)
                              VALUES (%s, repeat('b',64), repeat('c',64), 'complete', now())""", (tenant,))
        owner.execute(sql.SQL('CREATE ROLE {} LOGIN NOINHERIT').format(sql.Identifier(role)))
        try:
            stamp_grant = ('GRANT SELECT ON alembic_version TO {}' if case == 'table_select'
                           else 'GRANT SELECT (version_num) ON alembic_version TO {}')
            owner.execute(sql.SQL(stamp_grant).format(sql.Identifier(role)))
            for column in ['tenant_id', *([] if case == 'missing_archive_select' else ['archived_at']),
                           *(['body_digest'] if case == 'extra_sensitive_select' else [])]:
                owner.execute(sql.SQL('GRANT SELECT ({}) ON telegram_pilot_receipts TO {}').format(
                    sql.Identifier(column), sql.Identifier(role)))
            if case == 'extra_update':
                owner.execute(sql.SQL('GRANT UPDATE (version_num) ON alembic_version TO {}').format(sql.Identifier(role)))
            if case == 'public_extra_select':
                owner.execute('GRANT SELECT (body_digest) ON telegram_pilot_receipts TO PUBLIC')
            if case == 'public_extra_update':
                owner.execute('GRANT UPDATE (version_num) ON alembic_version TO PUBLIC')
            if case == 'stale_revision':
                owner.execute("UPDATE alembic_version SET version_num = '0056_telegram_pilot_receipts'")
            if case == 'inherited_app_role':
                owner.execute(sql.SQL('GRANT ai_app_user TO {}').format(sql.Identifier(role)))
            if case == 'missing_force_rls':
                owner.execute('ALTER TABLE telegram_pilot_receipts NO FORCE ROW LEVEL SECURITY')
            if case == 'unsafe_tenant_policy':
                owner.execute('ALTER POLICY telegram_pilot_tenant ON telegram_pilot_receipts USING (TRUE)')
            with psycopg.connect(host=owner.info.host, port=owner.info.port, dbname=name, user=role) as runtime:
                if case == 'ready':
                    rehearsal._verify_read_only_database(runtime, name)
                    assert runtime.execute('SHOW transaction_read_only').fetchone() == ('on',)
                    assert runtime.execute('SELECT current_user').fetchone() == (role,)
                else:
                    expected = {
                        'extra_update': 'unexpected privileges', 'table_select': 'unexpected privileges',
                        'missing_archive_select': 'expected readable columns', 'extra_sensitive_select': 'expected readable columns',
                        'public_extra_select': 'expected readable columns', 'public_extra_update': 'unexpected privileges',
                        'stale_revision': 'schema version', 'inherited_app_role': 'exact role membership',
                        'missing_force_rls': 'Forced rehearsal RLS', 'unsafe_tenant_policy': 'tenant visibility',
                        'missing_synthetic_row': 'tenant visibility',
                    }[case]
                    with pytest.raises(RuntimeError, match=expected):
                        rehearsal._verify_read_only_database(runtime, name)
        finally:
            owner.execute(sql.SQL('DROP OWNED BY {}').format(sql.Identifier(role)))
            owner.execute(sql.SQL('DROP ROLE {}').format(sql.Identifier(role)))


def test_marker_seed_works_with_a_nobypass_migration_owner_and_refuses_reuse():
    from pilot_rehearsal import SYNTHETIC_TENANTS, _verify_read_only_database

    socket = fixture_socket()
    route = {'host': str(socket), 'port': 55481}
    name = 'rex_rehearsal_' + uuid4().hex
    owner = 'rex_rehearsal_owner_fixture_' + uuid4().hex
    reader = 'rex_rehearsal_reader'
    seed = (Path(__file__).resolve().parents[2] / 'scripts' / 'rex_prepare_rehearsal_markers.sql').read_text()
    with psycopg.connect(**route, dbname='postgres', user='postgres', autocommit=True) as ctl:
        ctl.execute(sql.SQL('CREATE ROLE {} LOGIN NOSUPERUSER NOBYPASSRLS').format(sql.Identifier(owner)))
        try:
            ctl.execute(sql.SQL('CREATE ROLE {} LOGIN NOINHERIT').format(sql.Identifier(reader)))
            try:
                ctl.execute(sql.SQL('CREATE DATABASE {} OWNER {}').format(sql.Identifier(name), sql.Identifier(owner)))
                try:
                    with psycopg.connect(**route, dbname=name, user='postgres') as root:
                        root.execute(sql.SQL('ALTER SCHEMA public OWNER TO {}').format(sql.Identifier(owner)))
                    with psycopg.connect(**route, dbname=name, user=owner, autocommit=True) as migration_owner:
                        assert migration_owner.execute('SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user').fetchone() == (False, False)
                        migration_owner.execute('''
                            CREATE TABLE tenants (id uuid PRIMARY KEY, slug text NOT NULL, name text NOT NULL);
                            CREATE TABLE users (id uuid PRIMARY KEY);
                            CREATE TABLE alembic_version (version_num varchar(32) PRIMARY KEY);
                            INSERT INTO alembic_version VALUES ('0057_tg_receipt_retention');
                            CREATE TABLE telegram_pilot_receipts (
                                tenant_id uuid NOT NULL REFERENCES tenants(id),
                                receipt_key text NOT NULL, body_digest text NOT NULL,
                                phase text NOT NULL, archived_at timestamptz,
                                PRIMARY KEY (tenant_id, receipt_key)
                            );
                            ALTER TABLE telegram_pilot_receipts ENABLE ROW LEVEL SECURITY;
                            ALTER TABLE telegram_pilot_receipts FORCE ROW LEVEL SECURITY;
                            CREATE POLICY telegram_pilot_tenant ON telegram_pilot_receipts
                                USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid)
                                WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid);
                        ''')
                        migration_owner.execute(seed)
                        assert migration_owner.execute('SELECT id::text FROM tenants ORDER BY id').fetchall() == [(t,) for t in SYNTHETIC_TENANTS]
                        with pytest.raises(psycopg.errors.RaiseException, match='empty freshly migrated database'):
                            migration_owner.execute(seed)
                        migration_owner.rollback()
                        assert migration_owner.execute('SELECT count(*) FROM tenants').fetchone() == (2,)
                    with psycopg.connect(**route, dbname=name, user=reader) as runtime:
                        _verify_read_only_database(runtime, name)
                        assert runtime.execute('SHOW transaction_read_only').fetchone() == ('on',)
                finally:
                    ctl.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(name)))
            finally:
                ctl.execute(sql.SQL('DROP ROLE {}').format(sql.Identifier(reader)))
        finally:
            ctl.execute(sql.SQL('DROP ROLE {}').format(sql.Identifier(owner)))
