from app import ecb_reference as e


def test_explicit_historical_rate_and_exact_date(monkeypatch):
    calls=[]

    def get(url,args,**kwargs):
        calls.append((url,args,kwargs))
        return 'KEY,TIME_PERIOD,OBS_VALUE\nEXR.D.USD.EUR.SP00.A,2025-12-10,1.17\n'

    monkeypatch.setattr(e.public_provider_http,'get',get)
    out=e.lookup('ecb rate: USD 2025-12-10')
    assert '1 EUR = 1.17 USD' in out and 'not a buy or sell quote' in out
    assert 'No ECB reference rate' in e.lookup('ecb rate: USD 2025-12-11')
    assert e.lookup('ecb rate: SYP 2025-12-10') is None
    assert all(x[0].startswith('https://data-api.ecb.europa.eu/') for x in calls)
