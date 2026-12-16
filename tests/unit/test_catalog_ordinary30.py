import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


_ES={'pd_id':'2403036','brand_name':'Fixture','model_number':'A-22','annual_energy_use_kwh_yr':'263','date_qualified':'2022-10-13T00:00:00.000','markets':'omitted region'}
_RECALL={'RecallID':7938,'RecallNumber':'17057','Title':'Fixture notice','RecallDate':'2016-12-20T00:00:00','URL':'https://www.cpsc.gov/Recalls/2017/Fixture-Notice','ConsumerContact':'omitted contact'}
_AWARD={'id':'2005404','agency':'NSF','dirAbbr':'EDU','awardeeName':'Smithsonian Institution','title':'Fixture educational grant','date':'07/19/2020','abstractText':'omitted abstract'}


@pytest.mark.parametrize('slug,command,payload,needle,mismatch',[
    ('energy-star-fridge','energy star fridge: 2403036',[_ES],'263 kWh/year',[dict(_ES,pd_id='2403035')]),
    ('cpsc-recall-id','cpsc recall id: 7938',[_RECALL],'CPSC 17057',[dict(_RECALL,URL='https://example.test/Recalls/2017/Fixture-Notice')]),
    ('nsf-museum-education-award','nsf museum education award',{'response':{'award':[_AWARD]}},'Fixture educational grant',{'response':{'award':[dict(_AWARD,dirAbbr='WRONG')]}}),
])
def test_exact_public_metadata(monkeypatch,slug,command,payload,needle,mismatch):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p:calls.append((u,p)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'other-provider'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and needle in result and len(calls)==1 and 'omitted' not in result
    monkeypatch.setattr(public_provider_http,'get',lambda *_:mismatch)
    assert isinstance(quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)


def test_arabic_energy_question_requires_exact_public_id_and_opt_in(monkeypatch):
    hits=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p:hits.append((u,p)) or [_ES])
    enabled=frozenset({'energy-star-fridge'})
    assert quick_answers._provider_answer('بدي اعرف شو استهلاك ثلاجة إنرجي ستار لموديل عنا بالبيت',enabled) is None
    assert quick_answers._provider_answer('شو استهلاك ثلاجة إنرجي ستار: 2403036',frozenset({'other'})) is None
    assert not hits
    result=quick_answers.answer('شو استهلاك ثلاجة إنرجي ستار: 2403036',enable_provider_lookups=True,provider_allowlist=enabled)
    assert isinstance(result,ProviderReply) and 'مدرج بالسجل' in result and len(hits)==1
