from datetime import datetime,timezone
import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus

_now=datetime.now(timezone.utc)
_YR,_MONTH=(_now.year-1,12) if _now.month==1 else (_now.year,_now.month-1)
_CSV=f'# Test data\nyear,month,decimal date,average,deseasonalized,ndays,sdev,unc\n{_YR},{_MONTH},2026.45,423.12,420.02,21,1.0,0.4\n'
_BLN={'id':'ch.bafu.bundesinventare-bln','name':'BLN','fields':[{'name':'bln_obj','type':'INTEGER'},{'name':'bln_name','type':'VARCHAR','values':['not returned']}]}
_WHO={'IndicatorCode':'WSH_WATER_BASIC','IndicatorName':'Population using at least basic drinking-water services (%)','Language':'EN'}


@pytest.mark.parametrize('slug,command,payload,expected,wrong',[
    ('noaa-mauna-loa-co2','mauna loa monthly co2',_CSV,'423.12 ppm',_CSV.replace(',21,',',-1,')),
    ('swiss-bln-layer','swiss bln layer',_BLN,'Swiss federal inventory',dict(_BLN,id='a-different-layer')),
    ('who-basic-water-indicator','who basic drinking water indicator',_WHO,'WSH_WATER_BASIC',dict(_WHO,IndicatorCode='another-indicator')),
])
def test_exact_benign_reference(monkeypatch,slug,command,payload,expected,wrong):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p,**kw:calls.append((u,p,kw)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'off'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1 and 'not returned' not in result
    monkeypatch.setattr(public_provider_http,'get',lambda *_,**kw:wrong)
    assert isinstance(quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)
