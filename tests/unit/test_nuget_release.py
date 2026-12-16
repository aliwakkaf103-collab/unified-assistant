import pytest

from app import nuget_release as n, quick_answers


@pytest.fixture(autouse=True)
def clean():
    n._release.cache_clear()
    yield
    n._release.cache_clear()


PATH = n._BASE + 'newtonsoft.json/13.0.3.json'


def item(**patch):
    return {'@id': PATH, 'listed': True, 'published': '2023-03-08T07:42:54.647+00:00',
            'packageContent': 'https://example.test/package'} | patch


def test_exact_registered_package_no_download(monkeypatch):
    calls = []
    monkeypatch.setattr(n.public_provider_http,'get',lambda u,p:calls.append((u,p)) or item())
    r = quick_answers.answer('nuget release: Newtonsoft.Json 13.0.3', enable_provider_lookups=True, provider_allowlist=frozenset({'nuget-releases'}))
    assert '2023-03-08 UTC' in r and 'example.test' not in r
    assert 'تاريخ النشر' in n.lookup('إصدار NuGet: Newtonsoft.Json 13.0.3')
    assert n.lookup('nuget release: Newtonsoft.Json 13.0.3/asset') is None
    assert calls == [(PATH, {})]


@pytest.mark.parametrize('patch', [{'listed': False}, {'@id': 'https://example.test/other'}, {'published':'1900-01-01T00:00:00Z'}, {'published':None}])
def test_unlisted_wrong_or_sentinel(monkeypatch, patch):
    monkeypatch.setattr(n.public_provider_http,'get',lambda *a:item(**patch))
    assert 'could not be verified' in n.lookup('nuget release: Newtonsoft.Json 13.0.3')
