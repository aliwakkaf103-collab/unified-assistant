import pytest

from app import catalog_restored9, public_provider_http, quick_answers
from app.verified_source_reply import ProviderReply, ProviderStatus

CASES = {
 'nasa-small-body':('small body: 433',{'object':{'des':'433','fullname':'433 Eros','orbit_class':{'name':'Amor'}}},'Eros'),
 'emsc-quake':('emsc quake',{'features':[{'properties':{'mag':4,'time':'2026-12-16T12:34:00.0Z','flynn_region':'Example area'}}]},'Example area'),
 'geonet-quakes':('nz quakes',{'features':[{'properties':{'magnitude':4,'locality':'Example locality'}}]},'Example locality'),
 'uk-carbon-intensity':('uk carbon: 2026-12-15',{'data':[{'from':'2026-12-15T05:00Z','intensity':{'actual':42}}]},'42 gCO2/kWh'),
 'tfl-status':('tube status',[{'name':'Example line','lineStatuses':[{'statusSeverityDescription':'Good Service'}]}],'Example line'),
 'mlb-team':('mlb team: 147',{'teams':[{'id':147,'name':'Example team'}]},'Example team'),
 'ice-and-fire-character':('got character: 583',{'url':'https://example.test/583','name':'Example character'},'Example character'),
 'meal-recipe':('meal: Arrabiata',{'meals':[{'strMeal':'Example dish','idMeal':'01234'}]},'Example dish'),
 'poetrydb-poems':('poems by: Emily Dickinson',[{'title':'Example title'}],'Example title'),
}


def test_coverage():
    assert set(CASES) == {name for name,_,_ in catalog_restored9.ROUTES}


@pytest.mark.parametrize('slug', tuple(CASES))
def test_catalog_fixture(monkeypatch,slug):
    query,row,needle=CASES[slug]
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda url,params: calls.append((url,params)) or row)
    assert quick_answers._provider_answer(query, frozenset({'different'})) is None and not calls
    r=quick_answers.answer(query,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(r,ProviderReply) and needle in r and len(calls)==1
    monkeypatch.setattr(public_provider_http,'get',lambda *_:{'unknown':12})
    r=quick_answers.answer(query,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(r,ProviderStatus)


def test_poetrydb_only_sends_the_reviewed_public_author(monkeypatch):
    from app import public_provider_http,quick_answers
    from app.verified_source_reply import ProviderReply,ProviderStatus
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p:calls.append((u,p)) or [{'title':'Example title'}])
    ids=frozenset({'poetrydb-poems'})
    blocked=quick_answers._provider_answer('poems by: Private Fixture',ids)
    assert isinstance(blocked,ProviderStatus) and 'No name was sent' in blocked and not calls
    exact=quick_answers._provider_answer('poems by: emily dickinson',ids)
    assert isinstance(exact,ProviderReply) and 'https://poetrydb.org/author/Emily%20Dickinson/title' in exact
    assert calls==[('https://poetrydb.org/author/Emily%20Dickinson/title',{})]
