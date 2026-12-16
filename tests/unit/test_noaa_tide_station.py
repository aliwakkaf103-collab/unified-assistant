import pytest

from app import noaa_tide_station as n, quick_answers


@pytest.fixture(autouse=True)
def clear_cache():
    n._station.cache_clear()
    yield
    n._station.cache_clear()


def test_exact_tidal_station_allowlist(monkeypatch):
    calls = []
    record = {'stations': [{'id': '9414290', 'name': 'San Francisco', 'state': 'CA', 'tidal': True, 'ignored': 'not a level'}]}
    monkeypatch.setattr(n.public_provider_http, 'get', lambda u, p: calls.append((u, p)) or record)
    text = 'noaa tide station: 9414290'
    result = quick_answers.answer(text, enable_provider_lookups=True, provider_allowlist=frozenset({'noaa-tide-station'}))
    assert 'San Francisco, CA (9414290)' in result and 'not a water level' in result
    assert 'المصدر' in n.lookup('محطة مد وجزر NOAA: 9414290')
    assert n.lookup('noaa tide station: 9414290/measurements') is None
    assert calls == [(n._BASE + '9414290.json', {})]


@pytest.mark.parametrize('row', [{'id': '9414291', 'tidal': True}, {'id': '9414290', 'tidal': False}, {'id': '9414290', 'tidal': 1}, {}])
def test_wrong_non_tidal_or_missing(monkeypatch, row):
    monkeypatch.setattr(n.public_provider_http, 'get', lambda *a: {'stations': [row]})
    assert 'could be verified' in n.lookup('noaa tide station: 9414290')
