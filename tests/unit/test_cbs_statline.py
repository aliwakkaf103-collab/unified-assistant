import pytest

from app import cbs_statline as c, quick_answers


@pytest.fixture(autouse=True)
def clear():
    c._info.cache_clear()
    yield
    c._info.cache_clear()


def row(**patch):
    return {'Identifier':'70072ned','Title':'Regionale kerncijfers Nederland','TypedDataSet':'not shown'} | patch


def test_exact_sparse_catalog(monkeypatch):
    calls=[]
    monkeypatch.setattr(c.public_provider_http,'get',lambda u,p:calls.append((u,p)) or {'value':[row()]})
    assert 'Regionale kerncijfers Nederland' in quick_answers.answer('cbs table: 70072NED',enable_provider_lookups=True,provider_allowlist=frozenset({'cbs-statline'}))
    assert 'Statistics Netherlands' in c.lookup('جدول إحصاء هولندي: 70072ned')
    assert not c.lookup('cbs table: 70072ned?$select=more')
    assert calls==[(c._BASE+'70072ned/TableInfos',{'$select':'Title,Identifier'})]


@pytest.mark.parametrize('rows', [[],[row(Identifier='other')],[row(Title='')],[row(),row()]])
def test_no_inexact_or_ambiguous(monkeypatch, rows):
    monkeypatch.setattr(c.public_provider_http,'get',lambda *a:{'value':rows})
    assert 'could not be verified' in c.lookup('cbs table: 70072ned')
