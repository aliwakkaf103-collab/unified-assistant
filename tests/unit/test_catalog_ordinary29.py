import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


_SSB={'id':'07459','source':'Statistics Norway','category':'public','timeUnit':'Annual','language':'en','label':'Fixture Norway table','firstPeriod':'1980','lastPeriod':'2026'}
_PL={'id':'K1','name':'TERRITORIAL DIVISION'}


@pytest.mark.parametrize('slug,command,payload,expected,wrong',[
    ('ssb-population-table','ssb norway population table',_SSB,'1980–2026',dict(_SSB,id='00000')),
    ('poland-territorial-subject','poland territorial statistics catalog',_PL,'(K1)',dict(_PL,id='K3')),
    ('poland-territorial-subject','poland territorial statistics catalog',{'data':{'id':'K1','attributes':{'name':'TERRITORIAL DIVISION'}}},'(K1)',{'data':{'id':'K1','attributes':{'name':'WRONG SUBJECT'}}}),
])
def test_exact_catalog_subject_and_requested_shape(monkeypatch,slug,command,payload,expected,wrong):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p:calls.append((u,p)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'disabled'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1
    monkeypatch.setattr(public_provider_http,'get',lambda *_:wrong)
    assert isinstance(quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)
