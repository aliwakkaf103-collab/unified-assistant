from app import quick_answers, wikidata_lookup as w


def test_requested_label_language(monkeypatch):
    calls=[]

    def get(url, args):
        calls.append((url,args))
        return 'برلين'

    monkeypatch.setattr(w.public_provider_http,'get',get)
    assert 'برلين (Q64)' in quick_answers._provider_answer('ويكي بيانات: q64')
    assert calls == [('https://www.wikidata.org/w/rest.php/wikibase/v1/entities/items/Q64/labels/ar', {})]
    assert w.lookup('wikidata Q64?extra') is None
