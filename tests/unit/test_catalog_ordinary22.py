from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


_UTC=ZoneInfo('UTC')
_DATE=datetime.now(ZoneInfo('Europe/Lisbon')).date().isoformat()
_IPMA={'owner':'IPMA','country':'PT','globalIdLocal':1110600,'dataUpdate':datetime.now(_UTC).replace(tzinfo=None).isoformat(timespec='seconds'),'data':[{'forecastDate':_DATE,'tMin':'9.0','tMax':'15.5','precipitaProb':'76'}]}
_GOALS=[{'code':str(i),'uri':f'/v1/sdg/Goal/{i}','title':f'SDG fixture {i}'} for i in range(1,18)]


def _bis(unit='368'):
    dims={'series':[{'id':'FREQ','values':[{'id':'D'}]},{'id':'REF_AREA','values':[{'id':'US'}]}],'observation':[{'id':'TIME_PERIOD','values':[{'id':_DATE}]}]}
    attr={'dataset':[{'id':'UNIT_MEASURE','values':[{'id':unit}]}],'series':[{'id':'COMPILATION','values':[{'id':'mid-point of the Federal Reserve target rate'}]}]}
    return {'data':{'structure':{'dimensions':dims,'attributes':attr},'dataSets':[{'series':{'0:0':{'observations':{'0':['4.125']}}}}]}}


@pytest.mark.parametrize('slug,command,payload,expected,wrong',[
    ('ipma-lisbon-forecast','ipma lisbon forecast',_IPMA,'76%',dict(_IPMA,dataUpdate=(datetime.now(_UTC)-timedelta(days=3)).replace(tzinfo=None).isoformat(timespec='seconds'))),
    ('un-sdg-goal','un sdg: 4',_GOALS,'SDG fixture 4',_GOALS[:-1]),
    ('bis-us-policy-midpoint','bis us policy midpoint',_bis(),'4.125%',_bis('999')),
])
def test_exact_scope_and_disagreement(monkeypatch,slug,command,payload,expected,wrong):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p:calls.append((u,p)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'other'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1
    monkeypatch.setattr(public_provider_http,'get',lambda *_:wrong)
    assert isinstance(quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)


def test_new_bilingual_directory_examples_respect_allowlist(monkeypatch):
    def forbidden(*_):
        pytest.fail('directory must not make provider calls')
    monkeypatch.setattr(public_provider_http,'get',forbidden)
    allowed=frozenset({'un-sdg-goal','ipma-lisbon-forecast'})
    result=quick_answers.answer('أمثلة مصادر عامة؟',enable_provider_lookups=True,provider_allowlist=allowed)
    assert 'هدف تنمية أممي: 4' in result and 'نشرة طقس لشبونة البرتغالية' in result
    assert 'قانون بريطاني' not in result and 'أمثلة للمصادر العامة المفعّلة' in result
    assert 'هدف تنمية أممي: 4' not in quick_answers.answer('أمثلة مصادر عامة',enable_provider_lookups=False,provider_allowlist=allowed)
