import pytest

from app import nyc_catalog as n, quick_answers


@pytest.fixture(autouse=True)
def clear():
    n._view.cache_clear()
    yield
    n._view.cache_clear()


def item(**patch):
    return {'id': 'kh3d-xhq7', 'name': 'Queens Library Branches', 'viewType': 'tabular', 'publicationStage': 'published',
            'rowsUpdatedAt': 1783544158, 'description': 'not displayed'} | patch


def test_exact_table_catalog_dispatch(monkeypatch):
    calls = []
    monkeypatch.setattr(n.public_provider_http, 'get', lambda u,p: calls.append((u,p)) or item())
    r = quick_answers.answer('nyc dataset: kh3d-xhq7', enable_provider_lookups=True, provider_allowlist=frozenset({'nyc-open-data'}))
    assert 'Queens Library Branches (kh3d-xhq7)' in r and 'Catalog title only' in r and 'not displayed' not in r
    assert 'المصدر' in n.lookup('بيانات مدينة نيويورك: KH3D-XHQ7')
    assert n.lookup('nyc dataset: kh3d-xhq7/rows') is None
    assert calls == [(n._BASE + 'kh3d-xhq7.json', {})]


@pytest.mark.parametrize('patch', [{'id': 'wrong'}, {'publicationStage': 'draft'}, {'viewType': 'story'}, {'name': ''}])
def test_fails_closed(monkeypatch, patch):
    monkeypatch.setattr(n.public_provider_http, 'get', lambda *a: item(**patch))
    assert 'could not be verified' in n.lookup('nyc dataset: kh3d-xhq7')
