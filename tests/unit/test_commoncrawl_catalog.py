import pytest

from app import commoncrawl_catalog as c, quick_answers


@pytest.fixture(autouse=True)
def fresh():
    c._calendar.cache_clear()
    yield
    c._calendar.cache_clear()


def body(**patch):
    return {'id':'CC-MAIN-2025-05','name':'January 2025 Index','from':'2025-01-12T19:43:58','to':'2025-01-26T16:54:02',
            'cdx-api':'https://example.test/query'} | patch


def test_exact_collection_and_no_url_queries(monkeypatch):
    calls=[]
    monkeypatch.setattr(c.public_provider_http,'get',lambda u,p:calls.append((u,p)) or [body()])
    q='crawl catalog: CC-MAIN-2025-05'
    r=quick_answers.answer(q,enable_provider_lookups=True,provider_allowlist=frozenset({'commoncrawl-catalog'}))
    assert '2025-01-12 to 2025-01-26' in r and 'example.test' not in r
    assert 'January 2025' in c.lookup('أرشيف كومون كرول: cc-main-2025-05')
    assert not c.lookup('crawl catalog: https://example.test/')
    assert calls==[(c._ENDPOINT,{})]


@pytest.mark.parametrize('patch',[{'id':'other'},{'to':'2025-01-01T12:00:00'},{'from':'2025-02-31T12:00:00'},{'name':''}])
def test_invalid_catalog(monkeypatch,patch):
    monkeypatch.setattr(c.public_provider_http,'get',lambda *a:[body(**patch)])
    assert 'could not be verified' in c.lookup('crawl catalog: CC-MAIN-2025-05')
