import pytest

from app import exoplanet_lookup as e, quick_answers


@pytest.fixture(autouse=True)
def cache():
    e._record.cache_clear()
    yield
    e._record.cache_clear()


def test_fixed_query_cache_and_dispatch(monkeypatch):
    calls = []
    row = {'pl_name': 'TRAPPIST-1 e', 'hostname': 'TRAPPIST-1', 'discoverymethod': 'Transit', 'disc_year': 2017}
    monkeypatch.setattr(e.public_provider_http, 'get', lambda u, p: calls.append((u, p)) or [row])
    assert 'Discovery method: Transit | 2017' in quick_answers.answer('exoplanet: trappist-1 e', enable_provider_lookups=True)
    assert 'طريقة الاكتشاف' in e.lookup('كوكب خارجي: TRAPPIST-1 e')
    assert e.lookup('exoplanet: unknown planet') is None
    assert e.lookup('exoplanet: TRAPPIST-1 e extra') is None
    assert calls == [(e._BASE, {'query': e._QUERIES['TRAPPIST-1 e'], 'format': 'json'})]


@pytest.mark.parametrize('row', [{}, {'pl_name': 'TRAPPIST-1 e', 'disc_year': 2017}, {'pl_name': 'TRAPPIST-1 e', 'disc_year': True}])
def test_bad_records_fail_closed(monkeypatch, row):
    monkeypatch.setattr(e.public_provider_http, 'get', lambda *_: [row])
    assert 'could not be verified' in e.lookup('exoplanet: TRAPPIST-1 e')
