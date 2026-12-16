import pytest

from app import apache_catalog as a, quick_answers


@pytest.fixture(autouse=True)
def clean():
    a._catalog.cache_clear()
    yield
    a._catalog.cache_clear()


def row(**patch):
    return {'name':'Apache Commons Lang','pmc':'commons','source':'release-catalog','status':'active',
            'programming-language':['Java'], 'release':'not shown'} | patch


def test_only_known_active_catalog_project(monkeypatch):
    calls=[]
    monkeypatch.setattr(a.public_provider_http,'get',lambda u,p:calls.append((u,p)) or row())
    r=quick_answers.answer('apache project: commons-lang',enable_provider_lookups=True,provider_allowlist=frozenset({'apache-projects'}))
    assert 'Apache Commons Lang | Listed languages: Java' in r and 'not shown' not in r
    assert 'اللغات' in a.lookup('مشروع Apache: COMMONS-LANG')
    assert not a.lookup('apache project: commons-lang/versions')
    assert calls==[(a._BASE+'commons-lang.json',{})]


@pytest.mark.parametrize('patch',[{'name':'Other'}, {'status':'retired'}, {'programming-language':[]}])
def test_fail_closed(monkeypatch,patch):
    monkeypatch.setattr(a.public_provider_http,'get',lambda *a:row(**patch))
    assert 'could not be verified' in a.lookup('apache project: commons-lang')
