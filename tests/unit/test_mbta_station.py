import pytest

from app import mbta_station as m, quick_answers


@pytest.fixture(autouse=True)
def clear_cache():
    m._station.cache_clear()
    yield
    m._station.cache_clear()


def payload(ident='place-sstat', location_type=1):
    return {'data': {'id': ident, 'type': 'stop', 'attributes': {'name': 'South Station', 'municipality': 'Boston',
                     'location_type': location_type}, 'relationships': {'ignored': 'Do not print'}}}


def test_explicit_station_safe_fields_attribution_and_cache(monkeypatch):
    calls = []
    monkeypatch.setattr(m.public_provider_http, 'get', lambda u, p: calls.append((u, p)) or payload())
    r = quick_answers.answer('mbta station: place-sstat', enable_provider_lookups=True)
    assert 'South Station | Boston' in r and 'Data provider: MassDOT' in r and 'Do not print' not in r
    assert 'MassDOT' in m.lookup('محطة MBTA: PLACE-SSTAT')
    assert m.lookup('mbta station: place-sstat?x=1') is None
    assert calls == [(m._BASE + 'place-sstat', {'fields[stop]': 'name,municipality,location_type'})]


@pytest.mark.parametrize('row', [payload(ident='place-other'), payload(location_type=0), payload(location_type=True), {}])
def test_wrong_missing_or_nonstation(monkeypatch, row):
    monkeypatch.setattr(m.public_provider_http, 'get', lambda *_: row)
    assert 'could not be verified' in m.lookup('mbta station: place-sstat')
