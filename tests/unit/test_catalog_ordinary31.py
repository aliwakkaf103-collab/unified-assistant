import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


_BBC={'programme':{'pid':'b006m86d','title':'Fixture Programme','type':'brand','availability':'omitted availability'}}
_F1={'meeting_key':1214,'meeting_name':'British Grand Prix','country_name':'United Kingdom','year':2023,'date_start':'2023-07-07T11:30:00+00:00'}


@pytest.mark.parametrize('slug,command,payload,expected,wrong',[
    ('bbc-programme','bbc programme: b006m86d',_BBC,'Fixture Programme (brand; b006m86d)',{'programme':dict(_BBC['programme'],pid='b006m86e')}),
    ('openf1-british-meeting-2023','openf1 british meeting 2023',[_F1],'2023-07-07',[dict(_F1,meeting_key=2222)]),
])
def test_validated_catalog_record_only(monkeypatch,slug,command,payload,expected,wrong):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p:calls.append((u,p)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'off'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1 and 'omitted' not in result
    monkeypatch.setattr(public_provider_http,'get',lambda *_:wrong)
    assert isinstance(quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)
