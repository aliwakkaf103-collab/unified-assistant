"""Profile a fresh local API process and one allowlisted synthetic lookup.

Run this script against an exact checkout root, once per process; compare medians
across runs. No external provider request and no existing database is used.
"""
import json, os, statistics, sys, tempfile, time
from pathlib import Path
from unittest.mock import patch
root=Path(sys.argv[1]); runs=int(sys.argv[2]) if len(sys.argv)>2 else 11
for part in ('apps/api','packages/domain','packages/contracts','packages/policies','packages/providers','packages/persona','packages/helpers','packages/jobs','packages/voice'):
    sys.path.insert(0,str(root/part))
def snap():
    rss=next(int(x.split()[1]) for x in Path('/proc/self/status').read_text().splitlines() if x.startswith('VmRSS:'))
    return {'rss_kib':rss,'adapter_modules':sum(n.startswith(('app.catalog_ordinary','app.catalog_restored')) for n in sys.modules)}
with tempfile.TemporaryDirectory() as t:
    os.environ.update(APP_ENV='development',DATABASE_URL=f'sqlite:///{t}/local.sqlite3',MODEL_PROVIDER='mock',
        A30_LOCKDOWN='false',A30_PUBLIC_PROVIDER_LOOKUPS='true',A30_PUBLIC_PROVIDER_ALLOWLIST='montevideo-cultural-spaces-catalog')
    started=time.perf_counter()
    from app.main import app
    from app.db import db_session, init_db
    from app import quick_answers, public_provider_http, verified_source_reply
    from fastapi.testclient import TestClient
    import_ms=round((time.perf_counter()-started)*1000,2)
    init_db()
    c=TestClient(app)
    initial=snap()
    def ping():
        p=time.perf_counter(); r=c.get('/api/v1/readyz'); elapsed=(time.perf_counter()-p)*1000
        assert r.status_code==200
        return elapsed
    first=ping()
    before=[ping() for _ in range(runs)]
    payload={'success':True,'result':{'name':'intendencia-montevideo-espacios-culturales','title':'Espacios Culturales',
        'id':'c56493bf-e946-41ba-8b8f-ca2d1c05ef5a','state':'active','private':False,'type':'dataset','organization':{'name':'intendencia-montevideo'}}}
    start_lookup=time.perf_counter()
    with patch.object(public_provider_http,'get',return_value=payload) as outbound:
        result=quick_answers.answer('montevideo cultural spaces dataset',enable_provider_lookups=verified_source_reply.lookups_enabled(),provider_allowlist=verified_source_reply.provider_allowlist())
        assert type(result).__name__=='ProviderReply',str(result)
        outbound.assert_called_once()
    lookup_ms=round((time.perf_counter()-start_lookup)*1000,2)
    after=snap(); warm=[ping() for _ in range(runs)]
    print(json.dumps({'import_ms':import_ms,'startup':initial,'before_first_query_ready_ms':round(first,2),
        'median_warm_ready_pre_ms':round(statistics.median(before),2),'first_allowed_mock_lookup_ms':lookup_ms,
        'after_mock_lookup':after,'median_warm_ready_post_ms':round(statistics.median(warm),2)}))
