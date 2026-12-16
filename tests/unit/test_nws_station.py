from app import nws_station as n, quick_answers


def test_station_is_explicit_and_must_match(monkeypatch):
    data={'properties':{'stationIdentifier':'KSEA','name':'Seattle Tacoma Airport'}}
    monkeypatch.setattr(n.public_provider_http,'get',lambda *_:data)
    answer=quick_answers._provider_answer('nws station: ksea')
    assert answer.provider == 'US National Weather Service' and 'Seattle Tacoma Airport (KSEA)' in answer
    assert n.lookup('nws station: ../../KSEA') is None
    data['properties']['stationIdentifier']='KATL'
    assert 'could not be verified' in quick_answers._provider_answer('nws station: ksea')
