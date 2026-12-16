from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


def _rate(days_ago=0):
    day=(datetime.now(ZoneInfo('Australia/Sydney'))-timedelta(days=days_ago)).strftime('%d-%b-%Y')
    return '\n'.join(['F11.1  EXCHANGE RATES','Title,A$1=USD','Description,Example','Frequency,Daily','Type,Indicative','Units,USD','Source,RBA','Publication date,'+day,'Series ID,FXRUSD',day+',0.6702'])


_CRATE={'version':{'crate':'serde','num':'1.0.219','yanked':False,'license':'MIT OR Apache-2.0','dl_path':'omitted download'}}
_DEEZER={'type':'album','id':302127,'title':'Fixture Album','release_date':'2001-01-01','tracks':{'data':['not returned']}}


@pytest.mark.parametrize('slug,command,fixture,expected,wrong',[
    ('rba-aud-usd','rba aud usd',_rate(),'1 AUD = 0.6702 USD',_rate(20)),
    ('crates-release','crates release: serde 1.0.219',_CRATE,'MIT OR Apache-2.0',{'version':dict(_CRATE['version'],num='2.0.0')}),
    ('deezer-album','deezer album: 302127',_DEEZER,'Fixture Album (2001-01-01)',dict(_DEEZER,id=302128)),
])
def test_scope_and_exact_ids(monkeypatch,slug,command,fixture,expected,wrong):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p,**kw:calls.append((u,p,kw)) or fixture)
    assert quick_answers._provider_answer(command,frozenset({'disabled'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1
    assert 'not returned' not in result and 'omitted download' not in result
    monkeypatch.setattr(public_provider_http,'get',lambda *_,**kw:wrong)
    assert isinstance(quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)
