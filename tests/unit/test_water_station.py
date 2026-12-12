from app import quick_answers, water_station as w


def test_station_metadata_not_conditions(monkeypatch):
    row={'type':'Feature','properties':{'monitoring_location_number':'01646500','agency_code':'USGS','monitoring_location_name':'Potomac River'}}
    monkeypatch.setattr(w.public_provider_http,'get',lambda *_:row)
    out=quick_answers.answer('usgs water station: 01646500',enable_provider_lookups=True)
    assert 'Potomac River' in out and 'not water conditions or safety' in out
    row['properties']['agency_code']='other'
    assert 'could not be verified' in quick_answers.answer('usgs water station: 01646500',enable_provider_lookups=True)
