import pytest

from app import quick_answers, uk_bill as b


@pytest.fixture(autouse=True)
def clean():
    b._bill.cache_clear()
    yield
    b._bill.cache_clear()


def test_exact_catalog_only(monkeypatch):
    calls = []
    data = {'billId': 3760, 'shortTitle': 'Example Bill', 'originatingHouse': 'Lords', 'currentStage': {'description': 'Ignore stage'}}
    monkeypatch.setattr(b.public_provider_http, 'get', lambda u, p: calls.append((u, p)) or data)
    r = quick_answers.answer('uk bill: 3760', enable_provider_lookups=True, provider_allowlist=frozenset({'uk-parliament-bills'}))
    assert 'Example Bill (3760)' in r and 'Originating House: Lords' in r and 'Ignore stage' not in r
    assert 'المصدر' in b.lookup('مشروع قانون بريطاني: 3760')
    assert not b.lookup('uk bill: 3760/publications')
    assert calls == [(b._API + '3760', {})]


@pytest.mark.parametrize('row', [{'billId': 123}, {'billId': '3760', 'shortTitle': 'Wrong'}, {'billId': 3760}, []])
def test_missing_and_inexact(monkeypatch, row):
    monkeypatch.setattr(b.public_provider_http, 'get', lambda *a: row)
    assert 'could not be verified' in b.lookup('uk bill: 3760')
