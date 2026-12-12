import pytest

from app import ons_cpih as o, quick_answers


@pytest.fixture(autouse=True)
def fresh():
    o._series.cache_clear()
    yield
    o._series.cache_clear()


def dataset(months=None, **meta):
    return {'description': {'cdid': 'L55O', 'datasetId': 'MM23', 'unit': '%'} | meta,
            'months': [{'date': '2025 JUN', 'sourceDataset': 'MM23', 'value': '4.1'}] if months is None else months}


def test_exact_year_month_cached(monkeypatch):
    calls = []
    monkeypatch.setattr(o.public_provider_http, 'get', lambda u,p: calls.append((u,p)) or dataset())
    r = quick_answers.answer('uk cpih: 2025-06', enable_provider_lookups=True, provider_allowlist=frozenset({'uk-ons-cpih'}))
    assert '4.1%' in r and '12-month' in r and 'housing costs' in r
    assert 'معدل التضخم' in o.lookup('تضخم CPIH البريطاني: 2025-06')
    assert 'could not be verified' in o.lookup('uk cpih: 2025-05')
    assert o.lookup('uk cpih: 2025-06?series=other') is None
    assert calls == [(o._API, {})]


@pytest.mark.parametrize('data', [dataset(unit='index'), dataset(months=[]), dataset(months=[{'date': '2025 JUN', 'sourceDataset': 'MM23', 'value': 'NaN'}]), {}])
def test_wrong_or_missing_series_closed(monkeypatch, data):
    monkeypatch.setattr(o.public_provider_http, 'get', lambda *a: data)
    assert 'could not be verified' in o.lookup('uk cpih: 2025-06')
