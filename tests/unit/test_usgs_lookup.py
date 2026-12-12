from datetime import datetime, timezone

from app import quick_answers, usgs_lookup as u


def test_recent_catalog(monkeypatch):
    now = int(datetime.now(timezone.utc).timestamp()*1000)
    item = {'id':'us1234', 'properties':{'type':'earthquake','time':now-5000,'mag':2.1,'place':'Somewhere'}}
    monkeypatch.setattr(u.public_provider_http,'get',lambda *_: {'type':'FeatureCollection','metadata':{'generated':now-1000},'features':[item]})
    out = quick_answers._provider_answer('usgs past hour')
    assert 'not an alert' in out and 'M2.1' in out and 'UTC' in out
    assert 'https://earthquake.usgs.gov/earthquakes/eventpage/us1234' in out


def test_stale_feed(monkeypatch):
    monkeypatch.setattr(u.public_provider_http,'get',lambda *_: {'type':'FeatureCollection','metadata':{'generated':0},'features':[]})
    assert 'could not be verified' in quick_answers._provider_answer('usgs past hour')
    assert u.lookup('usgs on my street') is None
