"""Opt-in PG/Redis subprocess restart rehearsal with inert updates and synthetic sends only."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import redis
from fastapi.testclient import TestClient

from app import telegram_channel as tg

FIXTURE = r'''
import json, os, pathlib, sys
from fastapi.testclient import TestClient
from app import telegram_channel as tg
from app.main import app
from app.db import db_session

path=pathlib.Path(sys.argv[1]); stage=sys.argv[2]
secret=os.environ['TELEGRAM_WEBHOOK_SECRET']
endpoint='/api/v1/channels/telegram/webhook/restart-proof'
fixture={'update_id':22202,'message':{'chat':{'id':101,'type':'private'},'text':'Hello from the synthetic fixture'}}

def stub(chat_id, content):
    with path.open('a') as f: f.write(json.dumps([chat_id,content])+'\n')

tg.send_telegram_message=stub
tg.send_typing=lambda *_: None
headers={'X-Telegram-Bot-Api-Secret-Token':secret}
if stage in ('crash-after-receipt','crash-after-admission'):
    crash_id=22204 if stage=='crash-after-receipt' else 22205
    update=dict(fixture,update_id=crash_id)
    assert tg._pilot_transition(update,'restart-proof','receive')=='pending'
    if stage=='crash-after-admission':
        assert tg._pilot_transition(update,'restart-proof','start')=='admitted'
    os._exit(42)
with TestClient(app) as c:
    if stage=='first':
        a={'email':'restart@example.test','password':'9YX!xM3qw2NP#7sB','display_name':'Fixture','tenant_name':'Restart','tenant_slug':'restart-proof'}
        r=c.post('/api/v1/auth/register',json=a); assert r.status_code==201,r.text
        r=c.post('/api/v1/auth/session',json={k:a[k] for k in ('email','password')}); assert r.status_code==200,r.text
        auth={'Authorization':'Bearer '+r.json()['data']['access_token']}
        r=c.post('/api/v1/channels/telegram/link-code',headers=auth); assert r.status_code==201,r.text
        link={'update_id':22201,'message':{'chat':{'id':101,'type':'private'},'text':'/start '+r.json()['data']['code']}}
        assert c.post(endpoint,json=link,headers=headers).status_code==200
        assert c.post(endpoint,json=fixture).status_code==401
        assert c.post(endpoint,json=fixture,headers=headers).status_code==200
        assert c.post(endpoint,json=fixture,headers=headers).status_code==200
    else:
        assert not tg._seen_updates
        assert c.post(endpoint,json=fixture,headers=headers).status_code==(503 if stage=='no-redis' else 200)
        distinct={**fixture,'update_id':22203}
        if stage=='restart':
            recover=dict(fixture,update_id=22204)
            conflict={**recover,'message':{**fixture['message'],'text':'Different inert text'}}
            assert c.post(endpoint,json=conflict,headers=headers).status_code==409
            assert c.post(endpoint,json=recover,headers=headers).status_code==200
            assert c.post(endpoint,json=recover,headers=headers).status_code==200
            assert c.post(endpoint,json=dict(fixture,update_id=22205),headers=headers).status_code==503
        if stage=='no-redis':
            assert c.post(endpoint,json=distinct,headers=headers).status_code==503
        else:
            assert c.post(endpoint,json=distinct,headers=headers).status_code==200
with db_session() as conn:
    tid=str(conn.execute("select id from tenants where slug='restart-proof'").fetchone()['id'])
with db_session(tenant_id=tid) as conn:
    count=conn.execute('select count(*) as n from messages where content = ?', (fixture['message']['text'],)).fetchone()['n']
    assert count == (1 if stage in ('first','no-redis') else 3), (stage,count)
'''


def test_webhook_redelivery_after_fresh_python_process(tmp_path):
    db, rurl = os.getenv('PILOT_RESTART_TEST_DB_URL'), os.getenv('PILOT_RESTART_TEST_REDIS_URL')
    if not db or not rurl:
        pytest.skip('requires migrated throwaway PostgreSQL and Redis private Unix sockets')
    assert db.startswith('postgresql://ai_app_user@/') and 'host=/tmp/' in db
    assert rurl.startswith('unix:///tmp/')
    root = Path(__file__).resolve().parents[2]
    paths = ['apps/api','apps/worker',*(f'packages/{x}' for x in ('domain','contracts','policies','providers','persona','helpers','jobs','voice'))]
    env = {'PATH': os.environ['PATH'], 'PYTHONPATH': os.pathsep.join(str(root / p) for p in paths),
           'APP_ENV':'test','MODEL_PROVIDER':'mock','DATABASE_URL':db,'REDIS_URL':rurl,
           'A30_TEXT_ONLY_PILOT':'true','A30_PILOT_DURABLE_TELEGRAM':'true','TELEGRAM_WEBHOOK_SECRET':'fixture-only-no-real-key'}
    log = tmp_path / 'stub-receipts.ndjson'
    def run(stage, **override):
        proc=subprocess.run([sys.executable,'-c',FIXTURE,str(log),stage],cwd=root,env={**env,**override},text=True,capture_output=True,timeout=24)
        assert proc.returncode==(42 if stage.startswith('crash-after-') else 0), proc.stderr[-5500:]
        return len([json.loads(line) for line in log.read_text().splitlines()])
    assert run('first') == 2  # linking + one reply despite same-process retry
    with redis.Redis.from_url(rurl) as r:
        assert 0 < r.ttl('unified-pilot:telegram:receipt:22202') <= tg._PILOT_UPDATE_TTL_SECONDS
    assert run('no-redis',REDIS_URL=f'unix://{tmp_path}/absent.sock?db=0') == 2
    assert run('crash-after-receipt') == 2
    assert run('crash-after-admission') == 2
    assert run('restart') == 4  # one pre-dispatch recovery and one distinct update; no replay after admission
    with redis.Redis.from_url(rurl) as r:
        assert r.get('unified-pilot:telegram:receipt:22204').endswith(b':complete')
        assert r.get('unified-pilot:telegram:receipt:22205').endswith(b':admitted')
    inspection = subprocess.run([sys.executable, str(root / 'scripts/pilot_telegram_receipts.py')],
        env={**env, 'PILOT_RECEIPT_REDIS_URL':rurl}, capture_output=True, text=True, timeout=5)
    assert inspection.returncode==1  # an in-doubt receipt is an actionable finding
    assert json.loads(inspection.stdout)=={'counts':{'complete':4,'pending':0,'in_doubt':1,'malformed':0,'expired_during_scan':0},'partial':False,'snapshot':False}
    assert '22205' not in inspection.stdout and 'synthetic fixture' not in inspection.stdout
    failed = subprocess.run([sys.executable, str(root / 'scripts/pilot_telegram_receipts.py')],
        env={**env, 'PILOT_RECEIPT_REDIS_URL':f'unix://{tmp_path}/absent.sock?db=0'}, capture_output=True, text=True, timeout=5)
    assert failed.returncode==2 and 'unavailable' in failed.stdout and 'absent.sock' not in failed.stdout
