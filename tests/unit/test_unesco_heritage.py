import pytest

from app import quick_answers, unesco_heritage as u


@pytest.fixture(autouse=True)
def clean():
    u._record.cache_clear()
    yield
    u._record.cache_clear()


def row(**patch):
    return {'total_count':1,'results':[{'ich_public_ref':'1956','inscription_year':'2023','type_acronym':'USL',
            'title_en':'Traditional Syrian glassblowing','title_fr':'Le soufflage du verre traditionnel syrien','images':['not shown']} | patch]}


def test_sparse_catalog_licence_and_language(monkeypatch):
    calls=[]
    monkeypatch.setattr(u.public_provider_http,'get',lambda url,p:calls.append((url,p)) or row())
    r=quick_answers.answer('unesco heritage entry: 01956 en', enable_provider_lookups=True, provider_allowlist=frozenset({'unesco-intangible-heritage'}))
    assert 'Traditional Syrian glassblowing (ref. 01956)' in r and '2023 | Urgent Safeguarding' in r and 'CC BY-SA 4.0' in r
    assert 'soufflage' in u.lookup('تراث يونسكو: 1956 fr')
    assert not u.lookup('unesco heritage entry: 1956 en?images=true')
    assert len(calls)==1 and calls[0][1]['where']=='ich_public_ref=1956' and 'images' not in calls[0][1]['select']


@pytest.mark.parametrize('patch',[{'ich_public_ref':'other'},{'type_acronym':'OTHER'},{'inscription_year':'oops'},{'title_en':''}])
def test_fails_closed(monkeypatch,patch):
    monkeypatch.setattr(u.public_provider_http,'get',lambda *a:row(**patch))
    assert 'could not be verified' in u.lookup('unesco heritage entry: 1956 en')
