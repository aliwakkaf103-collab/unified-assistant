import pytest

from app import quick_answers, us_register as f


@pytest.fixture(autouse=True)
def fresh():
    f._entry.cache_clear()
    yield
    f._entry.cache_clear()


def data(**patch):
    return {'document_number': '2025-23463', 'title': 'Example Notice', 'type': 'Notice', 'publication_date': '2025-12-19', 'raw_text_url': 'https://example.test/body'} | patch


def test_fields_and_source_without_legal_effect(monkeypatch):
    calls = []
    monkeypatch.setattr(f.public_provider_http, 'get', lambda u,p: calls.append((u,p)) or data())
    r = quick_answers.answer('us register: 2025-23463', enable_provider_lookups=True, provider_allowlist=frozenset({'us-federal-register'}))
    assert 'Notice | 2025-12-19' in r and 'not official legal text' in r and 'example.test' not in r
    assert 'المصدر' in f.lookup('السجل الفدرالي الأمريكي: 2025-23463')
    assert f.lookup('us register: 2025-23463?url=1') is None
    assert calls == [(f._BASE + '2025-23463.json', {'fields[]': f._FIELDS})]


@pytest.mark.parametrize('patch', [{'document_number': '2025-11111'}, {'publication_date': '2025-02-31'}, {'type': []}, {'title': None}])
def test_wrong_or_incomplete(monkeypatch, patch):
    monkeypatch.setattr(f.public_provider_http, 'get', lambda *a: data(**patch))
    assert 'could be verified' in f.lookup('us register: 2025-23463')
