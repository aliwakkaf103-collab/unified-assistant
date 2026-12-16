import pytest

from app import fdroid_app as f, quick_answers

PKG='org.fdroid.fdroid'


@pytest.fixture(autouse=True)
def clean():
    f._suggested.cache_clear()
    yield
    f._suggested.cache_clear()


def data(**patch):
    return {'packageName':PKG,'suggestedVersionCode':2000053,'packages':[{'versionName':'2.0.3','versionCode':2000053},
            {'versionName':'3.0','versionCode':3000000}],'apk':'do not show'} | patch


def test_suggested_display_not_largest_version(monkeypatch):
    calls=[]
    monkeypatch.setattr(f.public_provider_http,'get',lambda u,p:calls.append((u,p)) or data())
    r=quick_answers.answer(f'f-droid app: {PKG}',enable_provider_lookups=True,provider_allowlist=frozenset({'fdroid-display'}))
    assert '2.0.3 (2000053)' in r and '3.0 (' not in r and 'do not show' not in r
    assert 'الإصدار المقترح' in f.lookup(f'تطبيق F-Droid: {PKG}')
    assert not f.lookup(f'f-droid app: {PKG}/apk')
    assert calls==[(f._BASE+PKG,{})]


@pytest.mark.parametrize('patch',[{'packageName':'other'},{'suggestedVersionCode':True},{'suggestedVersionCode':10},{'packages':[]}])
def test_no_guessed_suggestion(monkeypatch,patch):
    monkeypatch.setattr(f.public_provider_http,'get',lambda *a:data(**patch))
    assert 'could not be verified' in f.lookup(f'f-droid app: {PKG}')
