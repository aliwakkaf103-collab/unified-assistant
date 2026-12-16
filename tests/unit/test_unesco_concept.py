import pytest

from app import quick_answers, unesco_concept as u


@pytest.fixture(autouse=True)
def fresh():
    u._preferred.cache_clear()
    yield
    u._preferred.cache_clear()


def sample(lang='ar', value='تربية'):
    return {'results': {'bindings': [{'label': {'type': 'literal', 'xml:lang': lang, 'value': value}}]}}


def test_exact_label_language_and_no_query_user_text(monkeypatch):
    calls = []
    monkeypatch.setattr(u.public_provider_http, 'get', lambda url,p:calls.append((url,p)) or sample())
    r = quick_answers.answer('unesco concept: concept2 ar', enable_provider_lookups=True, provider_allowlist=frozenset({'unesco-thesaurus'}))
    assert 'تربية | concept2 (ar)' in r and 'CC BY-SA 3.0 IGO' in r
    assert 'تربية' in u.lookup('مصطلح UNESCO: concept2 AR')
    assert u.lookup('unesco concept: concept2 ar UNION extra') is None
    assert len(calls) == 1 and calls[0][0] == u._API and calls[0][1]['query'].endswith('LIMIT 2')


@pytest.mark.parametrize('body', [sample('en'), sample(value=''), {'results': {'bindings': []}}, {}])
def test_no_wrong_language_fallback(monkeypatch, body):
    monkeypatch.setattr(u.public_provider_http, 'get', lambda *a:body)
    assert 'could not be verified' in u.lookup('unesco concept: concept2 ar')
