from app import census_state as c, quick_answers


def test_exact_digits_and_verified_state(monkeypatch):
    calls=[]

    def get(url,args):
        calls.append(args)
        return {'features':[{'attributes':{'NAME':'California','STATE':'06'}}]}

    monkeypatch.setattr(c.public_provider_http,'get',get)
    assert 'California (FIPS 06)' in quick_answers.answer('us state fips: 06',enable_provider_lookups=True)
    assert c.lookup('us state fips: 06 OR 1=1') is None
    assert calls == [{'where':"STATE='06'",'outFields':'NAME,STATE','returnGeometry':'false','f':'json'}]
