from app import ag_climate as a, quick_answers


def test_gridded_not_forecast(monkeypatch):
    a._temperature.cache_clear()
    src={'geometry':{'coordinates':[36.3,33.5]},'properties':{'parameter':{'T2M':{'20250115':7.64}}},'parameters':{'T2M':{'units':'C'}}}
    monkeypatch.setattr(a.public_provider_http,'get',lambda *_:src)
    out=quick_answers.answer('crop climate: Damascus 2025-01-15',enable_provider_lookups=True)
    assert '7.64 °C' in out and 'not a station reading or forecast' in out
    assert a.lookup('crop climate: 33.5,36.3 2025-01-15') is None
    a._temperature.cache_clear()
    src['parameters']['T2M']['units']='F'
    assert 'could not be verified' in quick_answers.answer('crop climate: Damascus 2025-01-15',enable_provider_lookups=True)
