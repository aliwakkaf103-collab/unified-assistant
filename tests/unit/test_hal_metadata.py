import pytest

from app import hal_metadata as h, quick_answers


@pytest.fixture(autouse=True)
def cache():
    h._bib.cache_clear()
    yield
    h._bib.cache_clear()


def factory(**patch):
    return {'response': {'numFoundExact': True, 'numFound': 1, 'docs': [{'halId_s': 'hal-03666645', 'title_s': ['Example'], 'producedDateY_i': 2022}]} | patch}


def test_exact_and_only_fixed_fields(monkeypatch):
    calls = []
    monkeypatch.setattr(h.public_provider_http, 'get', lambda u, p: calls.append((u, p)) or factory())
    r = quick_answers.answer('hal record: hal-03666645', enable_provider_lookups=True, provider_allowlist=frozenset({'hal-archive'}))
    assert 'Example\nCataloged production year: 2022' in r
    assert 'سنة الإنتاج' in h.lookup('سجل HAL: HAL-03666645')
    assert h.lookup('hal record: hal-03666645 OR extra') is None
    assert calls == [(h._API, {'q': 'halId_s:"hal-03666645"', 'fl': 'halId_s,title_s,producedDateY_i', 'rows': 2, 'wt': 'json'})]


@pytest.mark.parametrize('patch', [{'numFoundExact': False}, {'numFound': 2}, {'docs': [{'halId_s': 'other'}]}])
def test_missing_or_ambiguous(monkeypatch, patch):
    monkeypatch.setattr(h.public_provider_http, 'get', lambda *a: factory(**patch))
    assert 'could not be verified' in h.lookup('hal record: hal-03666645')
