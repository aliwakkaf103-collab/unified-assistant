import pytest

from app import quick_answers, rubygems_version as r


@pytest.fixture(autouse=True)
def fresh():
    r._created.cache_clear()
    yield
    r._created.cache_clear()


def row(**patch):
    return {'name': 'rake', 'version': '13.2.1', 'platform': 'ruby', 'version_created_at': '2024-04-05T06:28:16.188Z',
            'gem_uri': 'https://example.test/file'} | patch


def test_exact_registry_and_no_file(monkeypatch):
    calls = []
    monkeypatch.setattr(r.public_provider_http, 'get', lambda u,p:calls.append((u,p)) or row())
    out = quick_answers.answer('gem version: rake 13.2.1', enable_provider_lookups=True, provider_allowlist=frozenset({'rubygems-versions'}))
    assert 'Registry release date: 2024-04-05 UTC' in out and 'example.test' not in out
    assert 'تاريخ النشر' in r.lookup('نسخة RubyGems: rake 13.2.1')
    assert r.lookup('gem version: rake 13.2.1/contents') is None
    assert calls == [(r._API + 'rake/versions/13.2.1.json', {})]


@pytest.mark.parametrize('patch',[{'name':'other'},{'platform':'java'},{'version':'latest'},{'version_created_at':'2024-02-31T06:28:16Z'}])
def test_nonmatching_release_rejected(monkeypatch, patch):
    monkeypatch.setattr(r.public_provider_http, 'get', lambda *a:row(**patch))
    assert 'could not be verified' in r.lookup('gem version: rake 13.2.1')
