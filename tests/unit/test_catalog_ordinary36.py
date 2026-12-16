import pytest
from app import public_provider_http,quick_answers,public_catalog_registry
from app.verified_source_reply import ProviderReply,ProviderStatus
from scripts import catalog_restoration_audit


_OSF={'data':{'id':'w6fkz','type':'nodes','attributes':{'title':'Fixture Education Project','public':True,'category':'project','description':'not displayed'}}}
_ZENODO={'id':10155614,'doi':'10.5281/zenodo.10155614','metadata':{'title':'Fixture SciPy citation','version':'v1.11.4','publication_date':'2023-11-18'},'files':['not displayed']}
_SWH={'url':'https://github.com/scipy/scipy','visit_types':['git'],'origin_visits_url':'not displayed'}


def test_catalog_registry_and_audit_are_synchronized():
    ids=[item[0] for item in public_catalog_registry.ROUTES]
    assert len(ids)==len(set(ids))
    expected=set(catalog_restoration_audit.HISTORICAL_EXAMPLES)|set(catalog_restoration_audit.NEW_EXAMPLES)
    assert set(ids)==expected


@pytest.mark.parametrize('slug,phrase,payload,expected,wrong',[
    ('osf-education-project','osf open science education example',_OSF,'Fixture Education Project',{'data':dict(_OSF['data'],attributes=dict(_OSF['data']['attributes'],public=False))}),
    ('zenodo-scipy-reference','zenodo scipy 1.11.4',_ZENODO,'Fixture SciPy citation',dict(_ZENODO,doi='10.5281/zenodo.10155615')),
    ('swh-scipy-origin','software heritage scipy origin',_SWH,'repository origin',dict(_SWH,url='https://github.com/unrelated/project')),
])
def test_exact_public_metadata_without_following_external_links(monkeypatch,slug,phrase,payload,expected,wrong):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p:calls.append((u,p)) or payload)
    assert quick_answers._provider_answer(phrase,frozenset({'off'})) is None and not calls
    result=quick_answers.answer(phrase,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1 and 'not displayed' not in result
    monkeypatch.setattr(public_provider_http,'get',lambda *_:wrong)
    assert isinstance(quick_answers.answer(phrase,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)
