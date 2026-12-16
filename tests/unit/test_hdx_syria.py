import pytest

from app import hdx_syria as h, quick_answers


@pytest.fixture(autouse=True)
def clear():
    h._citation.cache_clear()
    yield
    h._citation.cache_clear()


def row(**patch):
    return {'success': True,'result':{'name':h._ID,'title':'Syria education indicators','dataset_source':'UNESCO Institute for Statistics (UIS)',
            'private':False,'state':'active','license_id':'cc-by-igo','is_requestdata_type':False,'resources':['not displayed']} | patch}


def test_fixed_active_catalog_not_files(monkeypatch):
    calls=[]
    monkeypatch.setattr(h.public_provider_http,'get',lambda u,p:calls.append((u,p)) or row())
    r=quick_answers.answer('hdx syria education',enable_provider_lookups=True,provider_allowlist=frozenset({'hdx-syria-education'}))
    assert 'Syria education indicators' in r and 'CC BY-IGO' in r and 'not displayed' not in r
    assert 'الجداول' in h.lookup('بيانات HDX عن تعليم سوريا')
    assert not h.lookup('hdx syria education other data')
    assert calls==[(h._API,{'id':h._ID})]


@pytest.mark.parametrize('patch',[{'is_requestdata_type':True},{'license_id':'other'},{'private':True},{'dataset_source':'unknown'}])
def test_no_private_or_unlicensed_entries(monkeypatch,patch):
    monkeypatch.setattr(h.public_provider_http,'get',lambda *a:row(**patch))
    assert 'could not be verified' in h.lookup('hdx syria education')
