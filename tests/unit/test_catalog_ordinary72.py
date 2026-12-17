import httpx
import pytest

from app import public_provider_http as transport, quick_answers
from app import catalog_ordinary72 as adapter
from app.verified_source_reply import ProviderReply, ProviderStatus

SLUG = 'erara-lalande-astronomy-reference'
PHRASES = ('e-rara lalande astronomy reference', 'مرجع لالاند للفلك من إي رارا')
SOURCE = 'https://www.e-rara.ch/oai/'
QUERY = {'verb': 'GetRecord', 'metadataPrefix': 'oai_dc', 'identifier': '620571'}
RECORD = '''<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"
  xmlns:od="http://www.openarchives.org/OAI/2.0/oai_dc/" xmlns:dc="http://purl.org/dc/elements/1.1/">
<request verb="GetRecord" metadataPrefix="oai_dc" identifier="620571">https://www.e-rara.ch/oai/</request>
<GetRecord><record><header><identifier>oai:www.e-rara.ch:620571</identifier></header>
<metadata><od:dc><dc:title>Astronomie</dc:title><dc:creator>Lalande, Joseph Jérôme Le Français de</dc:creator>
<dc:identifier>doi:10.3931/e-rara-1931</dc:identifier><dc:identifier>https://unreviewed.example/scan</dc:identifier>
</od:dc></metadata></record></GetRecord></OAI-PMH>'''


def mock_http(monkeypatch, status=200, xml=RECORD, headers=None):
    calls = []
    client = httpx.Client(transport=httpx.MockTransport(lambda req: calls.append(req) or httpx.Response(status, text=xml, headers=headers)))
    def exact_stream(*args, **kwargs):
        assert kwargs.get('follow_redirects') is False
        return client.stream(*args, **kwargs)

    monkeypatch.setattr(transport.httpx, 'stream', exact_stream)
    monkeypatch.setattr(transport, '_NEXT', {})
    monkeypatch.setattr(transport, '_BUSY', set())
    return client, calls


@pytest.mark.parametrize('phrase', PHRASES)
def test_exact_erara_record_end_to_end_through_real_transport_policy(monkeypatch, phrase):
    client, calls = mock_http(monkeypatch)
    with client:
        reply = quick_answers.answer(phrase, enable_provider_lookups=True, provider_allowlist=frozenset({SLUG}))
    assert isinstance(reply, ProviderReply) and reply.provider == 'Swiss e-rara catalog'
    assert 'Astronomie' in reply and '10.3931/e-rara-1931' in reply and 'unreviewed.example' not in reply
    assert len(calls) == 1 and calls[0].method == 'GET'
    assert str(calls[0].url.copy_with(query=None)) == SOURCE
    assert sorted(calls[0].url.params.multi_items()) == sorted(QUERY.items())


@pytest.mark.parametrize('raw', [
    RECORD.replace('oai:www.e-rara.ch:620571', 'oai:www.e-rara.ch:other'),
    RECORD.replace('<header>', '<header status="deleted">'),
    RECORD.replace('<dc:title>Astronomie</dc:title>', '<dc:title>Astronomie</dc:title><dc:title>Extra</dc:title>'),
    RECORD.replace('doi:10.3931/e-rara-1931', 'doi:wrong'),
])
def test_unverified_catalog_record_is_not_returned(monkeypatch, raw):
    client, calls = mock_http(monkeypatch, xml=raw)
    with client:
        assert isinstance(quick_answers._provider_answer(PHRASES[0], frozenset({SLUG})), ProviderStatus)
    assert len(calls) == 1


def test_alternatives_are_never_dispatched_and_redirect_is_not_followed(monkeypatch):
    client, calls = mock_http(monkeypatch, status=302, headers={'Location': 'https://unreviewed.example/scan'})
    with client:
        for url, query in [(SOURCE.replace('https:', 'http:'), QUERY), (SOURCE + 'other', QUERY),
                           (SOURCE.replace('.ch/', '.ch:443/'), QUERY), (SOURCE, dict(QUERY, identifier='other')),
                           (SOURCE, {'verb': 'GetRecord', 'identifier': '620571'}),
                           (SOURCE, dict(QUERY, extra='synthetic'))]:
            with pytest.raises(transport.ProviderReadError):
                transport.get(url, query, text=True)
        assert calls == []
        assert quick_answers._provider_answer('e-rara find all books', frozenset({SLUG})) is None
        assert quick_answers._provider_answer(PHRASES[0], frozenset({'other'})) is None
        assert isinstance(quick_answers._provider_answer(PHRASES[0], frozenset({SLUG})), ProviderStatus)
    assert len(calls) == 1 and calls[0].url.host == 'www.e-rara.ch'


@pytest.mark.parametrize('marker', ['<!DOCTYPE OAI-PMH>', '<!ENTITY unused "synthetic text">'])
def test_document_declarations_are_rejected_before_xml_parsing(monkeypatch, marker):
    client, calls = mock_http(monkeypatch, xml=marker + RECORD)
    def unexpected_parse(*_):
        pytest.fail('declaration must be rejected before XML parsing')
    monkeypatch.setattr(adapter.ElementTree, 'fromstring', unexpected_parse)
    with client:
        assert isinstance(quick_answers._provider_answer(PHRASES[0], frozenset({SLUG})), ProviderStatus)
    assert len(calls) == 1


def test_shared_transport_byte_cap_rejects_oversized_response_before_adapter_parsing(monkeypatch):
    client, calls = mock_http(monkeypatch, xml='é' * 128_001)
    def unexpected_parse(*_):
        pytest.fail('oversized response must not reach XML parsing')
    monkeypatch.setattr(adapter.ElementTree, 'fromstring', unexpected_parse)
    with client, pytest.raises(transport.ProviderReadError) as rejected:
        transport.get(SOURCE, QUERY, text=True)
    assert rejected.value.code == 'response_bounds' and len(calls) == 1
