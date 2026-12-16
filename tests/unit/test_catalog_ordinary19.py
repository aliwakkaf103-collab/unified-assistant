from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


_TOKYO=datetime.now(ZoneInfo('Asia/Tokyo'))
_OSLO=datetime.now(ZoneInfo('Europe/Oslo'))
_JMA={'targetArea':'東京都','publishingOffice':'気象庁','reportDatetime':_TOKYO.isoformat(timespec='seconds'),'text':'Fixture forecast.'}


def _norges(base='USD',quote='NOK'):
    series=[{'id':k,'values':[{'id':v}]} for k,v in zip(('FREQ','BASE_CUR','QUOTE_CUR','TENOR'),('B',base,quote,'SP'),strict=True)]
    values={'observation':[{'id':'TIME_PERIOD','values':[{'id':_OSLO.date().isoformat()}]}],'series':series}
    return {'data':{'structure':{'dimensions':values},'dataSets':[{'series':{'0:0:0:0':{'observations':{'0':['10.3412']}}}}]}}


@pytest.mark.parametrize('slug,command,payload,expected,wrong',[
    ('jma-tokyo-forecast','jma tokyo forecast',_JMA,'Fixture forecast.',dict(_JMA,reportDatetime=(_TOKYO-timedelta(days=2)).isoformat(timespec='seconds'))),
    ('norges-bank-usd-nok','norges bank usd nok',_norges(),'1 USD = 10.3412 NOK',_norges('NOK','USD')),
])
def test_exact_fixed_sources(monkeypatch,slug,command,payload,expected,wrong):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p:calls.append((u,p)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'disabled'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1
    monkeypatch.setattr(public_provider_http,'get',lambda *_:wrong)
    assert isinstance(quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)
