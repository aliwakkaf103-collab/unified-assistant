import pytest

from app import nobel_lookup as n, quick_answers


@pytest.fixture(autouse=True)
def clean_cache():
    n._names.cache_clear()
    yield
    n._names.cache_clear()


def test_exact_person_and_org_and_cache(monkeypatch):
    calls = []
    row = {'awardYear': '2009', 'category': {'en': 'Literature'},
           'laureates': [{'knownName': {'en': 'Example Person'}}, {'orgName': {'en': 'Example Org'}}]}
    monkeypatch.setattr(n.public_provider_http, 'get', lambda u, p: calls.append((u, p)) or {'nobelPrizes': [row]})
    assert 'Example Person, Example Org' in quick_answers.answer('nobel award: 2009 literature', enable_provider_lookups=True)
    assert 'المصدر' in n.lookup('جائزة نوبل: 2009 literature')
    assert n.lookup('nobel award: 2009 literature?extra') is None
    assert calls == [(n._API, {'nobelPrizeYear': '2009', 'nobelPrizeCategory': 'lit', 'limit': 2})]


@pytest.mark.parametrize('row', [{'awardYear': '2008'}, {'awardYear': '2009', 'category': {'en': 'Peace'}},
                                  {'awardYear': '2009', 'category': {'en': 'Literature'}, 'laureates': []}])
def test_wrong_record_or_empty_fails(monkeypatch, row):
    monkeypatch.setattr(n.public_provider_http, 'get', lambda *_: {'nobelPrizes': [row]})
    assert 'could not be verified' in n.lookup('nobel award: 2009 literature')
