from app import quick_answers, ror_lookup as r


def test_expected_identifier_and_local_rate(monkeypatch):
    monkeypatch.setattr(r, '_LAST', float('-inf'))
    calls=[]

    def get(url,args):
        calls.append(url)
        return {'id':'https://ror.org/03yrm5c26','names':[{'value':'California Digital Library','types':['ror_display']}]}

    monkeypatch.setattr(r.public_provider_http,'get',get)
    assert 'California Digital Library' in quick_answers._provider_answer('ROR: 03yrm5c26')
    assert 'shortly' in quick_answers._provider_answer('ROR: 03yrm5c26')
    assert r.lookup('ror: https://other.test/03yrm5c26') is None
    assert len(calls)==1
