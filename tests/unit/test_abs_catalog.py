import pytest

from app import abs_catalog as a, quick_answers


@pytest.fixture(autouse=True)
def fresh():
    a._meta.cache_clear()
    yield
    a._meta.cache_clear()


def row(**patch):
    return {'data': {'dataflows': [{'id': 'CPI', 'agencyID': 'ABS', 'name': 'Consumer Price Index (CPI)', 'version': '2.0.0'} | patch]}}


def test_exact_bounded_dataflow_request(monkeypatch):
    calls = []
    monkeypatch.setattr(a.public_provider_http,'get',lambda u,p:calls.append((u,p)) or row())
    r = quick_answers.answer('abs dataflow: cpi', enable_provider_lookups=True, provider_allowlist=frozenset({'abs-dataflow'}))
    assert 'Consumer Price Index (CPI)' in r and 'catalog version 2.0.0' in r
    assert 'Consumer Price Index' in a.lookup('جدول إحصاء أسترالي: CPI')
    assert not a.lookup('abs dataflow: CPI?references=all')
    assert calls == [(a._BASE + 'CPI/latest', {'references':'none','detail':'allcompletestubs'})]


@pytest.mark.parametrize('patch', [{'id':'OTHER'},{'agencyID':'OTHER'},{'version':''},{'name':''}])
def test_missing_or_wrong_metadata(monkeypatch, patch):
    monkeypatch.setattr(a.public_provider_http,'get',lambda *args:row(**patch))
    assert 'could not be verified' in a.lookup('abs dataflow: CPI')
