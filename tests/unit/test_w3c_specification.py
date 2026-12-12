import pytest

from app import quick_answers, w3c_specification as w


@pytest.fixture(autouse=True)
def fresh():
    w._catalog.cache_clear()
    yield
    w._catalog.cache_clear()


def test_known_case_and_no_additional_links(monkeypatch):
    calls = []
    row = {'shortname':'WCAG22','title':'Web Content Accessibility Guidelines (WCAG) 2.2','description':'not shown'}
    monkeypatch.setattr(w.public_provider_http,'get',lambda u,p:calls.append((u,p)) or row)
    r = quick_answers.answer('w3c spec: wcag22', enable_provider_lookups=True, provider_allowlist=frozenset({'w3c-specifications'}))
    assert 'Accessibility Guidelines' in r and 'not shown' not in r
    assert 'Accessibility Guidelines' in w.lookup('مواصفة W3C: WCAG22')
    assert not w.lookup('w3c spec: WCAG22/versions')
    assert calls == [(w._BASE + 'WCAG22', {})]


@pytest.mark.parametrize('row',[{'shortname':'other','title':'wrong'},{'shortname':'WCAG22','title':''},[]])
def test_no_guess(monkeypatch,row):
    monkeypatch.setattr(w.public_provider_http,'get',lambda *a:row)
    assert 'could not be verified' in w.lookup('w3c spec: WCAG22')
