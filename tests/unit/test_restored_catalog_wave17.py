import pytest
from app import public_provider_http, quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


_NPI={'number':1881018208,'enumeration_type':'NPI-2','basic':{'organization_name':'TEST ORGANIZATION','status':'A'},'addresses':[{'telephone_number':'omitted phone'}]}
_TRIVIA={'id':'a'*32,'language':'en','text':'A fixture for the external trivia feed.'}


@pytest.mark.parametrize('slug,command,payload,expected,rejected',[
    ('npi-provider','npi: 1881018208',{'result_count':1,'results':[_NPI]},'TEST ORGANIZATION',{'result_count':1,'results':[dict(_NPI,enumeration_type='NPI-1')]}),
    ('random-fact','random fact',_TRIVIA,'not independently fact-checked',dict(_TRIVIA,text='[unexpected inline markup]')),
])
def test_bounded_lookup(monkeypatch,slug,command,payload,expected,rejected):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p:calls.append((u,p)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'off'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1
    assert 'omitted phone' not in result
    if slug=='npi-provider':
        assert calls[0][1]['enumeration_type']=='NPI-2'
        assert isinstance(quick_answers.answer('npi: 1881018209',enable_provider_lookups=True,provider_allowlist=frozenset({slug})), ProviderStatus)
        assert len(calls)==1
    monkeypatch.setattr(public_provider_http,'get',lambda *_:rejected)
    assert isinstance(quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)
