import pytest

from app import maven_version as m, quick_answers


@pytest.fixture(autouse=True)
def clear_cache():
    m._packaging.cache_clear()
    yield
    m._packaging.cache_clear()


def test_exact_registry_route_and_canonical_query(monkeypatch):
    calls = []
    response = {'response': {'numFound': 1, 'docs': [{'g': 'com.fasterxml.jackson.core', 'a': 'jackson-databind', 'v': '2.17.2', 'p': 'jar'}]}}
    monkeypatch.setattr(m.public_provider_http, 'get', lambda u, p: calls.append((u,p)) or response)
    assert 'jackson-databind:2.17.2 | jar' in quick_answers.answer('maven version: jackson-databind 2.17.2', enable_provider_lookups=True, provider_allowlist=frozenset({'maven-central'}))
    assert 'المصدر' in m.lookup('نسخة Maven: jackson-databind 2.17.2')
    assert m.lookup('maven version: jackson-databind 2.17.2 OR extra') is None
    assert calls == [(m._API, {'q': 'g:com.fasterxml.jackson.core AND a:jackson-databind AND v:2.17.2', 'rows': 2, 'wt': 'json'})]


@pytest.mark.parametrize('result', [{'response': {'numFound': 2}}, {'response': {'numFound': 1, 'docs': [{'a': 'wrong'}]}}, {}])
def test_missing_ambiguous_wrong_release(monkeypatch, result):
    monkeypatch.setattr(m.public_provider_http, 'get', lambda *a: result)
    assert 'did not provide' in m.lookup('maven version: jackson-databind 2.17.2')
