import pytest

from app import frankfurter_rate as f, quick_answers


@pytest.fixture(autouse=True)
def clear():
    f._quote.cache_clear()
    yield
    f._quote.cache_clear()


def sample(**patch):
    return {'date': '2024-05-15', 'base': 'EUR', 'quote': 'USD', 'rate': 1.0824} | patch


def test_exact_historical_blend_only(monkeypatch):
    calls = []
    monkeypatch.setattr(f.public_provider_http, 'get', lambda u,p: calls.append((u,p)) or sample())
    r = quick_answers.answer('fx reference: EUR USD 2024-05-15', enable_provider_lookups=True, provider_allowlist=frozenset({'frankfurter-fx'}))
    assert '1 EUR = 1.0824 USD' in r and 'not a live or executable quote' in r
    assert 'المصدر' in f.lookup('سعر صرف مرجعي: EUR USD 2024-05-15')
    assert 'could be verified' in f.lookup('fx reference: EUR USD 2024-05-18')
    assert f.lookup('fx reference: EUR USD 2024-05-15&providers=ecb') is None
    assert calls == [(f._BASE + 'usd', {'date': '2024-05-15'})]


@pytest.mark.parametrize('patch', [{'date': '2024-05-14'}, {'base': 'USD'}, {'rate': True}, {'rate': float('inf')}])
def test_no_date_substitution_or_bad_number(monkeypatch, patch):
    monkeypatch.setattr(f.public_provider_http, 'get', lambda *a: sample(**patch))
    assert 'could be verified' in f.lookup('fx reference: EUR USD 2024-05-15')
