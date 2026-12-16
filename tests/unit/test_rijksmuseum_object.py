import pytest

from app import quick_answers, rijksmuseum_object as r

ID = '200107928'


@pytest.fixture(autouse=True)
def clean():
    r._object.cache_clear()
    yield
    r._object.cache_clear()


def data(**patch):
    return {'id':r._PID + ID,'type':'HumanMadeObject','identified_by':[{'type':'Name','content':'De Nachtwacht',
            'language':[{'id':r._DUTCH}], 'classified_as':[{'id':r._PREFERRED}]}], 'representation':'do not fetch'} | patch


def test_exact_label_record_no_media(monkeypatch):
    calls = []
    monkeypatch.setattr(r.public_provider_http,'get',lambda u,p:calls.append((u,p)) or data())
    answer = quick_answers.answer(f'rijks object: {ID}', enable_provider_lookups=True, provider_allowlist=frozenset({'rijksmuseum-object'}))
    assert 'De Nachtwacht' in answer and 'do not fetch' not in answer and 'Dutch catalog title' in answer
    assert 'De Nachtwacht' in r.lookup(f'قطعة متحف ريكز: {ID}')
    assert not r.lookup(f'rijks object: {ID}?_profile=other')
    assert calls == [(r._BASE + ID, {'_profile':'la-framed','_mediatype':'application/ld+json'})]


@pytest.mark.parametrize('patch',[{'id':'other'},{'type':'Person'},{'identified_by':[]}])
def test_fail_closed(monkeypatch, patch):
    monkeypatch.setattr(r.public_provider_http,'get',lambda *a:data(**patch))
    assert 'could not be verified' in r.lookup(f'rijks object: {ID}')
