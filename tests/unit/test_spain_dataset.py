import pytest

from app import quick_answers, spain_dataset as s

SLUG = 'e05068001-mapas-estrategicos-de-ruido'


@pytest.fixture(autouse=True)
def fresh():
    s._title.cache_clear()
    yield
    s._title.cache_clear()


def item(**patch):
    return {'result': {'items': [{'_about': s._CATALOG + SLUG, 'license': s._LICENCE,
                'title': [{'_lang':'en','_value':'Strategic Noise maps'}], 'distribution':['not shown']} | patch]}}


def test_exact_language_and_no_file(monkeypatch):
    calls = []
    monkeypatch.setattr(s.public_provider_http,'get',lambda u,p:calls.append((u,p)) or item())
    text = f'spain dataset: {SLUG} en'
    r = quick_answers.answer(text, enable_provider_lookups=True, provider_allowlist=frozenset({'spain-open-data'}))
    assert 'Strategic Noise maps (en)' in r and 'not shown' not in r
    assert 'ما قدرت' in s.lookup(f'بيانات إسبانية: {SLUG} es')
    assert s.lookup(text+'?x') is None
    assert calls == [(s._BASE + SLUG + '.json', {}), (s._BASE + SLUG + '.json', {})]


@pytest.mark.parametrize('patch',[{'_about':'other'},{'license':'other'},{'title':[]}])
def test_no_wrong_catalog_results(monkeypatch,patch):
    monkeypatch.setattr(s.public_provider_http,'get',lambda *a:item(**patch))
    assert 'could not be verified' in s.lookup(f'spain dataset: {SLUG} en')
