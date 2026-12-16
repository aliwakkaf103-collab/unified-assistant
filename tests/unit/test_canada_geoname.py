import pytest

from app import canada_geoname as c, quick_answers


@pytest.fixture(autouse=True)
def clean_cache():
    c._record.cache_clear()
    yield
    c._record.cache_clear()


def test_only_fixed_key_and_official_fields(monkeypatch):
    calls = []
    record = {'id': 'EGNMO', 'name': 'Réservoir Gouin', 'category': 'O', 'concise': {'code': 'LAKE'}, 'latitude': 12.3}
    monkeypatch.setattr(c.public_provider_http, 'get', lambda u, p: calls.append((u, p)) or record)
    r = quick_answers.answer('cgn name: egnmo', enable_provider_lookups=True, provider_allowlist=frozenset({'canada-geonames'}))
    assert 'Réservoir Gouin | LAKE' in r and '12.3' not in r and 'Natural Resources Canada' in r
    assert 'Réservoir Gouin' in c.lookup('اسم جغرافي كندي: EGNMO')
    assert c.lookup('cgn name: EGNMO?foo') is None
    assert c.lookup('cgn name: Montréal') is None
    assert calls == [(c._BASE + 'EGNMO', {})]


@pytest.mark.parametrize('record', [{'id': 'EGNMO', 'category': 'H', 'name': 'example'}, {'id': 'OTHER', 'name': 'example'}, []])
def test_wrong_or_former_names_not_returned(monkeypatch, record):
    monkeypatch.setattr(c.public_provider_http, 'get', lambda *a: record)
    assert 'could not be verified' in c.lookup('cgn name: EGNMO')
