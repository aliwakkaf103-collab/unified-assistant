from app import crop_taxonomy as c, quick_answers


def test_exact_crop(monkeypatch):
    calls=[]

    def get(url, params):
        calls.append((url, params))
        return {'canonicalName':'Triticum aestivum','matchType':'EXACT','rank':'SPECIES','kingdom':'Plantae','usageKey':7795888}

    monkeypatch.setattr(c.public_provider_http, 'get', get)
    assert 'https://www.gbif.org/species/7795888' in quick_answers._provider_answer('تصنيف محصول: قمح')
    assert len(calls)==1 and calls[0][1]['name']=='Triticum aestivum'
    assert 'Choose' in quick_answers._provider_answer('crop taxonomy: unknown')
    assert len(calls)==1


def test_fuzzy_not_presented(monkeypatch):
    monkeypatch.setattr(c.public_provider_http, 'get', lambda *_: {'matchType':'FUZZY'})
    assert 'unavailable' in quick_answers._provider_answer('crop taxonomy: wheat')
