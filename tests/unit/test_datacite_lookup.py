import pytest

from app import datacite_lookup as d, quick_answers

DOI = '10.5281/zenodo.218740'


@pytest.fixture(autouse=True)
def clear_cache():
    d._metadata.cache_clear()
    yield
    d._metadata.cache_clear()


def item(**attrs):
    fields = {'doi': DOI, 'state': 'findable', 'publicationYear': 2016,
              'titles': [{'title': 'Alt', 'titleType': 'AlternativeTitle'}, {'title': 'Primary https://example.test/x'}],
              'url': 'https://example.test/item'} | attrs
    return {'data': {'id': DOI, 'type': 'dois', 'attributes': fields}}


def test_exact_dispatch_cache_and_source(monkeypatch):
    calls = []
    monkeypatch.setattr(d.public_provider_http, 'get', lambda u, p: calls.append((u, p)) or item())
    result = quick_answers.answer(f'datacite doi: {DOI}', enable_provider_lookups=True)
    assert 'Primary [link omitted] | 2016' in result and 'example.test' not in result
    assert 'المصدر' in d.lookup(f'معرّف داتاسايت: {DOI}')
    assert d.lookup(f'datacite doi: {DOI}?extra') is None
    assert calls == [(d._API + DOI, {})]


@pytest.mark.parametrize('override', [{'state': 'registered'}, {'doi': 'different'}, {'publicationYear': '2016'}, {'titles': []}])
def test_no_unverified_fields(monkeypatch, override):
    monkeypatch.setattr(d.public_provider_http, 'get', lambda *_: item(**override))
    assert 'did not provide' in d.lookup(f'datacite doi: {DOI}')
