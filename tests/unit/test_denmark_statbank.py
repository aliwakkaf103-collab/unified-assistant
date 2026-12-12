import pytest

from app import denmark_statbank as s, quick_answers


@pytest.fixture(autouse=True)
def fresh():
    s._catalog.cache_clear()
    yield
    s._catalog.cache_clear()


def test_exact_catalog_entry(monkeypatch):
    calls = []
    row = {'id': 'FOLK1A', 'active': True, 'text': 'Population at the first day of the quarter', 'unit': 'Number', 'contacts': ['not shown']}
    monkeypatch.setattr(s.public_provider_http, 'get', lambda u,p:calls.append((u,p)) or row)
    r = quick_answers.answer('dk statbank table: folk1a', enable_provider_lookups=True, provider_allowlist=frozenset({'denmark-statbank'}))
    assert 'Population at the first day' in r and 'Listed unit: Number' in r and 'not shown' not in r
    assert 'الوحدة المسجلة' in s.lookup('جدول إحصاء دنماركي: FOLK1A')
    assert s.lookup('dk statbank table: FOLK1A?lang=da') is None
    assert calls == [(s._BASE + 'FOLK1A', {'format': 'JSON', 'lang': 'en'})]


@pytest.mark.parametrize('row', [{'id': 'FOLK1A', 'active': False}, {'id': 'OTHER', 'active': True}, {'id': 'FOLK1A', 'active': True, 'text': ''}, []])
def test_no_ineligible_entry(monkeypatch, row):
    monkeypatch.setattr(s.public_provider_http, 'get', lambda *a:row)
    assert 'could not be verified' in s.lookup('dk statbank table: FOLK1A')
