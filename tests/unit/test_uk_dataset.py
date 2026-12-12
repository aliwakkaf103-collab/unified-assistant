import pytest

from app import quick_answers, uk_dataset as u


@pytest.fixture(autouse=True)
def clear_cache():
    u._metadata.cache_clear()
    yield
    u._metadata.cache_clear()


def item(**patch):
    return {'success': True, 'result': {'name': 'cabinet-office-energy-use', 'state': 'active', 'private': False,
            'unpublished': False, 'license_id': 'uk-ogl', 'title': 'Energy use', 'organization': {'title': 'Cabinet Office'},
            'resources': [{'url': 'https://example.test/private'}]} | patch}


def test_exact_public_metadata_not_assets(monkeypatch):
    calls = []
    monkeypatch.setattr(u.public_provider_http, 'get', lambda url, p: calls.append((url, p)) or item())
    question = 'uk dataset: cabinet-office-energy-use'
    result = quick_answers.answer(question, enable_provider_lookups=True, provider_allowlist=frozenset({'uk-dataset'}))
    assert 'Energy use | Cabinet Office' in result and 'example.test' not in result
    assert 'National Data Library' in u.lookup('بيانات بريطانية: cabinet-office-energy-use')
    assert u.lookup(question + '&private=true') is None
    assert calls == [(u._API, {'id': 'cabinet-office-energy-use'})]


@pytest.mark.parametrize('patch', [{'private': True}, {'unpublished': True}, {'license_id': ''}, {'name': 'wrong'}])
def test_ineligible_catalog_entry_rejected(monkeypatch, patch):
    monkeypatch.setattr(u.public_provider_http, 'get', lambda *a: item(**patch))
    assert 'could not be verified' in u.lookup('uk dataset: cabinet-office-energy-use')
