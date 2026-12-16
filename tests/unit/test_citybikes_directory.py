import pytest

from app import citybikes_directory as b, quick_answers


@pytest.fixture(autouse=True)
def clean():
    b._name.cache_clear()
    yield
    b._name.cache_clear()


def item(**patch):
    return {'network': {'id':'bixi-toronto','name':'Bike Share Toronto','stations':['do not display']} | patch}


def test_directory_only_and_attribution(monkeypatch):
    calls = []
    monkeypatch.setattr(b.public_provider_http,'get',lambda u,p:calls.append((u,p)) or item())
    r = quick_answers.answer('bike share network: bixi-toronto', enable_provider_lookups=True, provider_allowlist=frozenset({'citybikes-directory'}))
    assert 'Bike Share Toronto' in r and b._HOME in r and 'do not display' not in r
    assert 'المصدر' in b.lookup('شبكة دراجات عامة: BIXI-TORONTO')
    assert b.lookup('bike share network: bixi-toronto?fields=stations') is None
    assert calls == [(b._BASE + 'bixi-toronto', {'fields':'id,name'})]


@pytest.mark.parametrize('patch',[{'id':'other'},{'name':''},{'name':None}])
def test_inexact_or_missing(monkeypatch,patch):
    monkeypatch.setattr(b.public_provider_http,'get',lambda *a:item(**patch))
    assert 'could not be verified' in b.lookup('bike share network: bixi-toronto')
