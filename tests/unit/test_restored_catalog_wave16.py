from datetime import datetime, timedelta, timezone
import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


_NOW=datetime.now(timezone.utc)
_TIME=(_NOW+timedelta(days=1)).strftime('%Y-%b-%d %H:%M')
_AST={'count':1,'fields':['dist','des','cd'],'data':[['0.0136','Test Body',_TIME]]}
_ISS={'NORAD_CAT_ID':25544,'OBJECT_NAME':'ISS (ZARYA)','EPOCH':_NOW.replace(tzinfo=None).isoformat(timespec='seconds'),'MEAN_MOTION':15.5}
_TRIAL={'protocolSection':{'identificationModule':{'nctId':'NCT06750055','briefTitle':'Gait study'},'statusModule':{'overallStatus':'RECRUITING'},'eligibilityModule':{'eligibilityCriteria':'not displayed'}}}


@pytest.mark.parametrize('slug,command,payload,expected,wrong',[
    ('nasa-asteroid-approaches','asteroid approaches',_AST,'0.013600 AU',dict(_AST,data=[['1.0','Outside range',_TIME]])),
    ('celestrak-tle','satellite tle: 25544',[_ISS],'ISS (NORAD 25544)',[dict(_ISS,NORAD_CAT_ID=1)]),
    ('clinical-trial','trial: NCT06750055',_TRIAL,'Gait study (NCT06750055): recruiting',{'protocolSection':{'identificationModule':{'nctId':'NCT06750056','briefTitle':'Other trial'},'statusModule':{'overallStatus':'RECRUITING'}}}),
])
def test_public_record_boundaries(monkeypatch,slug,command,payload,expected,wrong):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p:calls.append((u,p)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'disabled'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1
    assert '15.5' not in result and 'not displayed' not in result
    if slug=='clinical-trial':
        assert calls[0][1]=={'fields':'NCTId,BriefTitle,OverallStatus'}
    monkeypatch.setattr(public_provider_http,'get',lambda *_:wrong)
    assert isinstance(quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)


def test_nasa_next_ignores_prior_calendar_day_event(monkeypatch):
    old=(_NOW-timedelta(hours=1)).strftime('%Y-%b-%d %H:%M')
    monkeypatch.setattr(public_provider_http,'get',lambda *_:dict(_AST,count=2,data=[['0.01','Prior entry',old],*_AST['data']]))
    result=quick_answers.answer('asteroid approaches',enable_provider_lookups=True,provider_allowlist=frozenset({'nasa-asteroid-approaches'}))
    assert 'Test Body' in result and 'Prior entry' not in result
