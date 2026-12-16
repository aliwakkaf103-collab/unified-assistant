from datetime import datetime,timezone,timedelta
from zoneinfo import ZoneInfo
import pytest
from app import public_provider_http, quick_answers
from app.verified_source_reply import ProviderReply, ProviderStatus


_NOW=datetime.now(timezone.utc)
_ID='11111111-2222-3333-4444-555555555555'
_ISS={'id':25544,'name':'iss','units':'kilometers','latitude':2.5,'longitude':-3.2,'altitude':412,'timestamp':int(_NOW.timestamp())}
_ESPN={'leagues':[{'slug':'eng.1'}]}
_FDA={'set_id':_ID,'effective_time':'20240218','openfda':{'generic_name':['ASPIRIN']},'indications_and_usage':['not returned']}
_CBR={'Date':_NOW.astimezone(ZoneInfo('Europe/Moscow')).isoformat(timespec='seconds'),'Valute':{'USD':{'CharCode':'USD','Nominal':1,'Value':83.3603}}}


@pytest.mark.parametrize('slug,command,payload,expected,rejected',[
    ('iss-position','iss position',_ISS,'412 km',dict(_ISS,timestamp=int((_NOW-timedelta(hours=1)).timestamp()))),
    ('espn-scoreboard','premier league today',dict(_ESPN,events=[]),'lists no fixtures',dict(_ESPN,events=[{'date':'2000-01-01T18:00Z','name':'Wrong day fixture'}])),
    ('openfda-label','fda label: aspirin',{'results':[_FDA]},_ID,{'results':[dict(_FDA,openfda={'generic_name':['VITAMIN C']})]}),
    ('dailymed-label','dailymed: aspirin',{'data':[{'title':'ASPIRIN TABLET','setid':_ID}]},'ASPIRIN TABLET',{'data':[{'title':'VITAMIN C TABLET','setid':_ID}]}),
    ('cbr-rates','cbr rates',_CBR,'83.3603',dict(_CBR,Date='2000-01-01T00:00:00+03:00')),
])
def test_verified_read_and_mismatch(monkeypatch,slug,command,payload,expected,rejected):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p:calls.append((u,p)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'not-enabled'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1
    assert 'not returned' not in result
    if slug=='espn-scoreboard':
        assert calls[0][1]=={'dates':datetime.now(ZoneInfo('Europe/London')).strftime('%Y%m%d')}
    monkeypatch.setattr(public_provider_http,'get',lambda *_:rejected)
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderStatus)
