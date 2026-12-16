import pytest

from app import iana_media as i, quick_answers


@pytest.fixture(autouse=True)
def fresh():
    i._registry.cache_clear()
    yield
    i._registry.cache_clear()


def test_exact_and_filters_registry_references(monkeypatch):
    calls = []
    body = 'Name,Template,Reference\ncsv,text/csv,[RFC 4180]; [RFC 7111]; [ignore]\n'
    monkeypatch.setattr(i.public_provider_http, 'get', lambda *a, **kw: calls.append((a,kw)) or body)
    r = quick_answers.answer('iana media type: text/csv', enable_provider_lookups=True, provider_allowlist=frozenset({'iana-media-types'}))
    assert 'RFC 4180, RFC 7111' in r and 'ignore' not in r
    assert 'مراجع' in i.lookup('نوع وسائط IANA: text/CSV')
    assert i.lookup('iana media type: application/json') is None
    assert i.lookup('iana media type: text/csv?q=1') is None
    assert calls == [((i._URL, {}), {'text': True})]


@pytest.mark.parametrize('body', ['Name,Template,Reference\ncsv,text/csv,[RFC 4180]\ncsv,text/csv,[RFC 7111]\n', 'wrong', 'Name,Template,Reference\ncsv,text/wrong,[RFC 4180]\n'])
def test_ambiguous_or_malformed(monkeypatch, body):
    monkeypatch.setattr(i.public_provider_http, 'get', lambda *_, **__: body)
    assert 'could not be verified' in i.lookup('iana media type: text/csv')
