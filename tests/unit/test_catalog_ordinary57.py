import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


@pytest.mark.parametrize('slug,phrase,dataset,title,uuid,owner',[
    ('dublin-city-libraries-catalog','فهرس بيانات مكتبات دبلن','dublin-city-libraries','Libraries DCC',
     '208ebdaa-93a2-400e-8007-2a75ce8cd13b','dublin-city-council'),
    ('barcelona-museum-data-catalog','barcelona museums dataset','dades-museus-exposicions',
     "Museums and exhibitions' data of the city of Barcelona",'d3d4ec97-2a74-40aa-a54d-dcad7de3dee6','cultura-i-oci'),
])
def test_only_expected_dataset_is_available_as_a_reference(monkeypatch,slug,phrase,dataset,title,uuid,owner):
    calls=[]
    payload={'success':True,'result':{'id':uuid,'title':title,'name':dataset,'state':'active','private':False,'type':'dataset',
                                    'organization':{'name':owner},'resources':[{'name':'unrequested resource'}]}}
    monkeypatch.setattr(public_provider_http,'get',lambda u,p:calls.append((u,p)) or payload)
    assert quick_answers._provider_answer(phrase,frozenset({'other'})) is None and not calls
    options=dict(enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    out=quick_answers.answer(phrase,**options)
    assert isinstance(out,ProviderReply) and title in out and 'unrequested resource' not in out
    assert len(calls)==1 and calls[0][1]=={'id':dataset}
    payload['result']['organization']['name']='wrong-publisher'
    assert isinstance(quick_answers.answer(phrase,**options),ProviderStatus)
