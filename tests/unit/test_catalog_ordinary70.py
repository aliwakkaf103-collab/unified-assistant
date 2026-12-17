import pytest

from app import public_provider_http as transport, quick_answers
from app.verified_source_reply import ProviderReply, ProviderStatus

SLUG = 'finto-yso-libraries-reference'
_CONCEPT = 'http://www.yso.fi/onto/yso/p2787'
_SCHEME = 'http://www.yso.fi/onto/yso/'
_SOURCE = 'https://api.finto.fi/rest/v1/yso/data'
QUERIES = ('finto libraries subject reference', 'مرجع موضوع المكتبات بفنتو')


def node():
    return {'uri': _CONCEPT, 'type': ['skos:Concept'], 'inScheme': {'uri': _SCHEME},
            'prefLabel': [{'lang': 'en', 'value': 'libraries'}, {'lang': 'fi', 'value': 'kirjastot'}],
            'related': 'unrequested provider data'}


@pytest.mark.parametrize('phrase', QUERIES)
def test_finto_exact_metadata_is_the_only_requested_result(monkeypatch, phrase):
    calls = []

    def read(url, params):
        calls.append((url, params))
        return {'graph': [node(), {'uri': 'https://unrequested.example/extra'}]}

    monkeypatch.setattr(transport, 'get', read)
    result = quick_answers.answer(phrase, enable_provider_lookups=True, provider_allowlist=frozenset({SLUG}))
    assert isinstance(result, ProviderReply) and result.provider == 'National Library of Finland Finto'
    assert 'libraries / kirjastot' in result and 'unrequested' not in result
    assert calls == [(_SOURCE, {'uri': _CONCEPT, 'format': 'application/ld+json'})]


@pytest.mark.parametrize('drift', ('duplicate', 'scheme', 'missing-language', 'conflicting-label'))
def test_finto_rejects_scope_or_identity_drift(monkeypatch, drift):
    concept = node()
    graph = [concept]
    if drift == 'duplicate':
        graph.append(node())
    elif drift == 'scheme':
        concept['inScheme'] = {'uri': 'https://wrong.example/'}
    elif drift == 'missing-language':
        concept['prefLabel'].pop()
    else:
        concept['prefLabel'].append({'lang': 'en', 'value': 'changed'})
    monkeypatch.setattr(transport, 'get', lambda *_: {'graph': graph})
    assert isinstance(quick_answers._provider_answer(QUERIES[0], frozenset({SLUG})), ProviderStatus)


def test_finto_rejects_arbitrary_params_and_never_routes_free_text(monkeypatch):
    def forbidden(*_, **__):
        raise AssertionError('unexpected transport')

    monkeypatch.setattr(transport.httpx, 'stream', forbidden)
    with pytest.raises(transport.ProviderReadError) as exc:
        transport.get(_SOURCE, {'uri': 'http://www.yso.fi/onto/yso/p0', 'format': 'application/ld+json'})
    assert exc.value.code == 'query_rejected'
    assert quick_answers._provider_answer('finto lookup my library account', frozenset({SLUG})) is None
    assert quick_answers._provider_answer(QUERIES[0], frozenset({'unknown'})) is None
