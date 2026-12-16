import pytest

from app import ietf_rfc as rfc, quick_answers


@pytest.fixture(autouse=True)
def clean_cache():
    rfc._metadata.cache_clear()
    yield
    rfc._metadata.cache_clear()


def test_exact_metadata_no_abstract(monkeypatch):
    calls = []
    row = {'name': 'rfc8259', 'title': 'Example https://example.test/', 'std_level': 'Internet Standard', 'abstract': 'ignored bytes'}
    monkeypatch.setattr(rfc.public_provider_http, 'get', lambda u, p: calls.append((u, p)) or row)
    s = quick_answers.answer('ietf rfc: 8259', enable_provider_lookups=True)
    assert 'RFC 8259: Example [link omitted]' in s and 'Internet Standard' in s and 'ignored bytes' not in s
    assert 'المصدر' in rfc.lookup('وثيقة IETF: 8259')
    assert rfc.lookup('ietf rfc: 8259?other') is None
    assert calls == [('https://datatracker.ietf.org/doc/rfc8259/doc.json', {})]


@pytest.mark.parametrize('row', [{'name': 'rfc2', 'title': 'Irrelevant'}, {'name': 'rfc8259', 'title': ''}, []])
def test_fails_closed(monkeypatch, row):
    monkeypatch.setattr(rfc.public_provider_http, 'get', lambda *_: row)
    assert 'did not provide' in rfc.lookup('ietf rfc: 8259')
