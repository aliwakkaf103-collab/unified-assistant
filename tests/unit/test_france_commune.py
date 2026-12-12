import pytest

from app import france_commune as f, quick_answers


@pytest.fixture(autouse=True)
def clean():
    f._area.cache_clear()
    yield
    f._area.cache_clear()


def test_exact_sparse_request_and_cache(monkeypatch):
    calls = []
    row = {'code': '69123', 'nom': 'Lyon', 'departement': {'nom': 'Rhône'}, 'region': {'nom': 'Auvergne-Rhône-Alpes'}, 'population': 5}
    monkeypatch.setattr(f.public_provider_http, 'get', lambda u, p: calls.append((u, p)) or row)
    r = quick_answers.answer('fr commune: 69123', enable_provider_lookups=True, provider_allowlist=frozenset({'france-commune'}))
    assert 'Lyon (69123) | Rhône | Auvergne-Rhône-Alpes' in r
    assert 'المصدر' in f.lookup('بلدية فرنسية: 69123')
    assert f.lookup('fr commune: Lyon') is None
    assert calls == [(f._BASE + '69123', {'fields': 'code,nom,departement,region'})]


@pytest.mark.parametrize('row', [{'code': '69124', 'nom': 'Other'}, {'code': '69123', 'nom': ''}, []])
def test_failure_cannot_invent_municipality(monkeypatch, row):
    monkeypatch.setattr(f.public_provider_http, 'get', lambda *a: row)
    assert 'could not be verified' in f.lookup('fr commune: 69123')
