import pytest

from app import france_education as f, quick_answers


@pytest.fixture(autouse=True)
def fresh():
    f._directory.cache_clear()
    yield
    f._directory.cache_clear()


def response(ident='0110413P', total=1):
    return {'total_count': total, 'results': [{f._ID: ident, 'nom_etablissement': 'Ecole primaire',
            'type_etablissement': 'Ecole', 'nom_commune': 'Montolieu', 'telephone': 'not displayed'}]}


def test_exact_uai_sparse_fields_and_attribution(monkeypatch):
    calls = []
    monkeypatch.setattr(f.public_provider_http, 'get', lambda url, params: calls.append((url, params)) or response())
    r = quick_answers.answer('fr school uai: 0110413P', enable_provider_lookups=True, provider_allowlist=frozenset({'france-education'}))
    assert 'Ecole primaire | Ecole | Montolieu' in r and 'Licence Ouverte 2.0' in r and 'not displayed' not in r
    assert 'Montolieu' in f.lookup('مؤسسة تعليمية فرنسية: 0110413p')
    assert f.lookup('fr school uai: 0110413P OR extra') is None
    assert calls == [(f._API, {'where': 'identifiant_de_l_etablissement="0110413P"',
                               'select': 'identifiant_de_l_etablissement,nom_etablissement,type_etablissement,nom_commune', 'limit': 2})]


@pytest.mark.parametrize('body', [response(ident='0110414P'), response(total=2), response(total=True), {}])
def test_no_wrong_or_ambiguous_contact_listings(monkeypatch, body):
    monkeypatch.setattr(f.public_provider_http, 'get', lambda *a: body)
    assert 'could not be verified' in f.lookup('fr school uai: 0110413P')
