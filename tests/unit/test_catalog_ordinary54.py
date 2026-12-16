import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


@pytest.mark.parametrize('slug,phrase,url,record,title,category',[
    ('chicago-park-boundaries-catalog','فهرس حدود حدائق شيكاغو','https://data.cityofchicago.org/api/views/ej32-qgdr',
     'ej32-qgdr','Parks - Chicago Park District Park Boundaries (current)','Parks & Recreation'),
    ('seattle-library-checkouts-catalog','seattle public library checkouts dataset','https://data.seattle.gov/api/views/tmmm-ytt6',
     'tmmm-ytt6','Checkouts by Title','Community and Culture'),
])
def test_socrata_catalog_reports_only_exact_public_dataset(monkeypatch,slug,phrase,url,record,title,category):
    calls=[]
    item={'id':record,'name':title,'category':category,'publicationStage':'published','provenance':'official','viewType':'tabular',
          'owner':{'displayName':'unrequested metadata'},'rows':[{'value':'not needed'}]}
    monkeypatch.setattr(public_provider_http,'get',lambda u,p:calls.append((u,p)) or item)
    assert quick_answers._provider_answer(phrase,frozenset({'excluded'})) is None and not calls
    opts=dict(enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    out=quick_answers.answer(phrase,**opts)
    assert isinstance(out,ProviderReply) and record in out and 'unrequested metadata' not in out
    assert calls==[(url,{})]
    item['publicationStage']='unpublished'
    assert isinstance(quick_answers.answer(phrase,**opts),ProviderStatus)


def test_exact_catalog_title_with_wrong_record_id_fails(monkeypatch):
    monkeypatch.setattr(public_provider_http,'get',lambda *_:{'id':'different','name':'Checkouts by Title','category':'Community and Culture',
                                                             'publicationStage':'published','provenance':'official','viewType':'tabular'})
    assert isinstance(quick_answers.answer('seattle public library checkouts dataset',enable_provider_lookups=True,
                                           provider_allowlist=frozenset({'seattle-library-checkouts-catalog'})),ProviderStatus)


def test_tree_canopy_reference_requires_exact_catalog_address(monkeypatch):
    url='https://data.baltimorecity.gov/datasets/bniajfi::percent-of-area-covered-by-trees-community-statistical-area'
    def page(known):
        return f'<head><title>Percent of Area Covered by Trees</title><meta property="og:url" content="{known}"></head>'
    options=dict(enable_provider_lookups=True,provider_allowlist=frozenset({'baltimore-tree-canopy-catalog'}))
    monkeypatch.setattr(public_provider_http,'get',lambda *a,**kw:page(url))
    assert isinstance(quick_answers.answer('مرجع بيانات الغطاء الشجري في بالتيمور',**options),ProviderReply)
    monkeypatch.setattr(public_provider_http,'get',lambda *a,**kw:page('https://example.test/wrong'))
    assert isinstance(quick_answers.answer('مرجع بيانات الغطاء الشجري في بالتيمور',**options),ProviderStatus)
