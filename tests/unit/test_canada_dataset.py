import pytest

from app import canada_dataset as c, quick_answers

ID = 'e27c6eba-3c5d-4051-9db2-082dc6411c2c'


@pytest.fixture(autouse=True)
def clear():
    c._record.cache_clear()
    yield
    c._record.cache_clear()


def item(**patch):
    return {'success': True, 'result': {'id': ID, 'title': 'Canadian Geographical Names', 'private': False,
            'state': 'active', 'license_id': 'ca-ogl-lgo', 'organization': {'title': 'Natural Resources Canada'},
            'resources': [{'url': 'https://example.test/file'}]} | patch}


def test_catalog_identity_and_metadata_only(monkeypatch):
    calls = []
    monkeypatch.setattr(c.public_provider_http, 'get', lambda u,p: calls.append((u,p)) or item())
    r = quick_answers.answer(f'canada dataset: {ID}', enable_provider_lookups=True, provider_allowlist=frozenset({'canada-open-government'}))
    assert 'Canadian Geographical Names' in r and 'Open Government Licence' in r and 'example.test' not in r
    assert 'المصدر' in c.lookup(f'بيانات كندية: {ID}')
    assert c.lookup(f'canada dataset: {ID}?x') is None
    assert calls == [(c._API, {'id': ID})]


@pytest.mark.parametrize('patch', [{'private': True}, {'state': 'draft'}, {'license_id': 'other'}, {'id': 'wrong'}])
def test_unverified_not_displayed(monkeypatch, patch):
    monkeypatch.setattr(c.public_provider_http, 'get', lambda *a: item(**patch))
    assert 'could not be verified' in c.lookup(f'canada dataset: {ID}')
