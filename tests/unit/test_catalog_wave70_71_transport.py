"""Exercise actual policy and parsing with a non-network HTTPX fixture."""
import httpx
import pytest

from app import public_provider_http as transport, quick_answers
from app.verified_source_reply import ProviderReply, ProviderStatus
from tests.unit.test_catalog_ordinary70 import node as finto_node
from tests.unit.test_catalog_ordinary71 import fixture as joconde_fixture


CASES = (
    ('finto-yso-libraries-reference', 'finto libraries subject reference',
     'https://api.finto.fi/rest/v1/yso/data',
     {'uri': 'http://www.yso.fi/onto/yso/p2787', 'format': 'application/ld+json'},
     lambda: {'graph': [finto_node()]}),
    ('france-joconde-dataset-catalog', 'france joconde museum dataset',
     'https://www.data.gouv.fr/api/1/datasets/collections-des-musees-de-france-base-joconde/',
     {}, joconde_fixture),
)


@pytest.mark.parametrize('slug,phrase,url,query,payload', CASES)
@pytest.mark.parametrize('redirect', [False, True])
def test_fixed_route_full_transport_policy(monkeypatch, slug, phrase, url, query, payload, redirect):
    calls = []

    def send(req):
        calls.append(req)
        if redirect:
            return httpx.Response(302, headers={'Location': 'https://unapproved.example/not-followed'})
        return httpx.Response(200, json=payload())

    with httpx.Client(transport=httpx.MockTransport(send)) as client:
        monkeypatch.setattr(transport.httpx, 'stream', client.stream)
        monkeypatch.setattr(transport, '_NEXT', {})
        monkeypatch.setattr(transport, '_BUSY', set())
        endpoint = httpx.URL(url)
        alternate_paths = (url.replace('https://', 'http://', 1),
                           str(endpoint.copy_with(host='unapproved.example')),
                           url.replace(endpoint.host, f'{endpoint.host}:443', 1),
                           url + 'unreviewed', url + '?unreviewed=1')
        for alternate in alternate_paths:
            with pytest.raises(transport.ProviderReadError) as denied:
                transport.get(alternate, query)
            assert denied.value.code == 'path_rejected'
        with pytest.raises(transport.ProviderReadError) as denied:
            transport.get(url, dict(query, unreviewed='1'))
        assert denied.value.code == 'query_rejected'
        assert calls == [] and not transport._NEXT
        outcome = quick_answers.answer(phrase, enable_provider_lookups=True, provider_allowlist=frozenset({slug}))
        assert isinstance(outcome, ProviderStatus if redirect else ProviderReply)
        assert len(calls) == 1
        actual = calls[0]
        assert actual.method == 'GET' and str(actual.url.copy_with(query=None)) == url
        assert dict(actual.url.params) == query and actual.headers['accept'] == 'application/json'
