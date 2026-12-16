from datetime import datetime,timedelta,timezone
import httpx
import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


_NOW=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
_STATS={'has_more':False,'items':[{'total_answers':2500,'total_questions':1200,'total_users':404040}]}
_TAG={'url':'https://taginfo.openstreetmap.org/api/4/tag/stats?key=amenity&value=library','data_until':_NOW,'data':[{'type':k,'count':v} for k,v in [('all',12),('nodes',4),('ways',7),('relations',1)]]}


@pytest.mark.parametrize('slug,command,payload,expected,wrong',[
    ('stackoverflow-site-stats','stackoverflow site stats',_STATS,'1,200 questions and 2,500 answers',dict(_STATS,items=[])),
    ('osm-library-tag-count','osm library tag count',_TAG,'amenity=library: 12',dict(_TAG,data_until=(datetime.now(timezone.utc)-timedelta(days=7)).strftime('%Y-%m-%dT%H:%M:%SZ'))),
])
def test_aggregate_counts_only(monkeypatch,slug,command,payload,expected,wrong):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p:calls.append((u,p)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'unrelated'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1
    assert '404040' not in result and '404,040' not in result
    monkeypatch.setattr(public_provider_http,'get',lambda *_:wrong)
    assert isinstance(quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)


@pytest.mark.parametrize('returned,earliest',[({},160),({'backoff':120},220)])
def test_stack_exchange_payload_backoff_extends_existing_minimum(monkeypatch,returned,earliest):
    seen=[]
    client=httpx.Client(transport=httpx.MockTransport(lambda r:seen.append(r) or httpx.Response(200,json=returned)))
    monkeypatch.setattr(public_provider_http.httpx,'stream',client.stream)
    monkeypatch.setattr(public_provider_http,'_NEXT',{})
    monkeypatch.setattr(public_provider_http,'_BUSY',set())
    now=[100]
    monkeypatch.setattr(public_provider_http.time,'monotonic',lambda:now[0])
    url='https://api.stackexchange.com/2.3/info'
    assert public_provider_http.get(url,{'site':'stackoverflow'})==returned
    now[0]=earliest-1
    with pytest.raises(public_provider_http.ProviderReadError) as caught:
        public_provider_http.get(url,{'site':'stackoverflow'})
    assert caught.value.code=='local_cooldown' and len(seen)==1
    now[0]=earliest
    assert public_provider_http.get(url,{'site':'stackoverflow'})==returned and len(seen)==2
