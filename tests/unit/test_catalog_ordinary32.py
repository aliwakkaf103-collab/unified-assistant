import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


_ERA={'type':'Collection','id':'reanalysis-era5-single-levels','title':'ERA5 hourly data on single levels fixture'}
_TOPO={'status':'OK','results':[{'dataset':'srtm90m','location':{'lat':35.3606,'lng':138.7274},'elevation':3737}]}
_FEMA_ITEM={'disasterNumber':4332,'state':'TX','declarationTitle':'HURRICANE HARVEY','declarationDate':'2017-08-25T00:00:00.000Z'}


@pytest.mark.parametrize('slug,command,payload,expected,wrong',[
    ('era5-catalog-entry','era5 catalog entry',_ERA,'reanalysis-era5-single-levels',dict(_ERA,id='other')),
    ('fuji-elevation-grid','fuji elevation grid',_TOPO,'3737 m',{'status':'OK','results':[dict(_TOPO['results'][0],location={'lat':30,'lng':20})]}),
    ('fema-harvey-archive','fema harvey archived declaration',{'DisasterDeclarationsSummaries':[_FEMA_ITEM,_FEMA_ITEM]},'2017-08-25',{'DisasterDeclarationsSummaries':[_FEMA_ITEM,dict(_FEMA_ITEM,declarationDate='2017-08-27T00:00:00.000Z')]}),
])
def test_bounded_public_lookup_and_exact_match(monkeypatch,slug,command,payload,expected,wrong):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p:calls.append((u,p)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'off'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1
    monkeypatch.setattr(public_provider_http,'get',lambda *_:wrong)
    assert isinstance(quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)
