import pytest

from app import doaj_journal as d, quick_answers


@pytest.fixture(autouse=True)
def clear():
    d._journal.cache_clear()
    yield
    d._journal.cache_clear()


def response(issn='1748-9326', total=1):
    return {'total': total, 'results': [{'bibjson': {'eissn': issn, 'title': 'Environmental Research Letters',
            'publisher': {'name': 'IOP Publishing'}, 'article': 'not displayed'}}]}


def test_exact_eissn_and_no_articles(monkeypatch):
    calls = []
    monkeypatch.setattr(d.public_provider_http, 'get', lambda u,p:calls.append((u,p)) or response())
    r = quick_answers.answer('doaj journal: 1748-9326', enable_provider_lookups=True, provider_allowlist=frozenset({'doaj-journal'}))
    assert 'Environmental Research Letters' in r and 'IOP Publishing' in r and 'not displayed' not in r
    assert 'Environmental Research Letters' in d.lookup('دورية DOAJ: 1748-9326')
    assert 'could not be verified' in d.lookup('doaj journal: 1748-9327')
    assert not d.lookup('doaj journal: 1748-9326?q=x')
    assert calls == [(d._BASE + 'bibjson.eissn%3A%221748-9326%22', {'pageSize': 2})]


@pytest.mark.parametrize('body', [response(issn='1234-5678'), response(total=2), {}])
def test_wrong_or_ambiguous(monkeypatch,body):
    monkeypatch.setattr(d.public_provider_http,'get',lambda *a:body)
    assert 'could not be verified' in d.lookup('doaj journal: 1748-9326')
