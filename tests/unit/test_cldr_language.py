import pytest

from app import cldr_language as c, quick_answers


@pytest.fixture(autouse=True)
def clear():
    c._list.cache_clear()
    yield
    c._list.cache_clear()


def entry(lang='ar', value='الفرنسية'):
    return {'main':{'ar':{'identity':{'language':lang},'localeDisplayNames':{'languages':{'fr':value}}}}}


def test_versioned_exact_locale_and_no_guess(monkeypatch):
    calls=[]
    monkeypatch.setattr(c.public_provider_http,'get',lambda u,p:calls.append((u,p)) or entry())
    r=quick_answers.answer('cldr language: fr ar',enable_provider_lookups=True,provider_allowlist=frozenset({'unicode-cldr-language'}))
    assert 'الفرنسية | fr (ar)' in r and '48.2.0' in r
    assert 'الفرنسية' in c.lookup('اسم لغة CLDR: FR AR')
    assert 'could not be verified' in c.lookup('cldr language: xyz ar')
    assert not c.lookup('cldr language: fr ar?source=other')
    assert calls==[(c._DATA+'ar/languages.json',{})]


@pytest.mark.parametrize('body',[entry(lang='en'),entry(value=''),{}])
def test_wrong_or_missing_locale_fails(monkeypatch,body):
    monkeypatch.setattr(c.public_provider_http,'get',lambda *a:body)
    assert 'could not be verified' in c.lookup('cldr language: fr ar')
