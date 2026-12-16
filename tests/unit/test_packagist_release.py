import pytest

from app import packagist_release as p, quick_answers

PKG='monolog/monolog'


@pytest.fixture(autouse=True)
def clear():
    p._tags.cache_clear()
    yield
    p._tags.cache_clear()


def body(**patch):
    return {'minified':'composer/2.0','packages':{PKG:[{'version':'3.7.0','version_normalized':'3.7.0.0',
            'published-time':'2024-06-28T09:41:13+00:00','time':'2024-06-27T09:40:51+00:00'} | patch]}}


def test_uses_registry_not_author_date(monkeypatch):
    calls=[]
    monkeypatch.setattr(p.public_provider_http,'get',lambda u,k:calls.append((u,k)) or body())
    r=quick_answers.answer(f'packagist release: {PKG} 3.7.0',enable_provider_lookups=True,provider_allowlist=frozenset({'packagist-release'}))
    assert '2024-06-28 UTC' in r and '2024-06-27' not in r
    assert 'تاريخ النشر' in p.lookup(f'إصدار Packagist: {PKG} 3.7.0')
    assert not p.lookup(f'packagist release: {PKG} 3.7.0~dev')
    assert calls==[(p._API+PKG+'.json',{})]


@pytest.mark.parametrize('patch',[{'published-time': None},{'version_normalized':'3.7.1.0'},{'version':'3.7.1'}])
def test_no_inherited_or_wrong_dates(monkeypatch,patch):
    monkeypatch.setattr(p.public_provider_http,'get',lambda *a:body(**patch))
    assert 'could not be verified' in p.lookup(f'packagist release: {PKG} 3.7.0')
