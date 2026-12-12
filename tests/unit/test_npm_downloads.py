from app import npm_downloads as n, quick_answers


def test_interval_exact_and_no_unsafe_inference(monkeypatch):
    result={'downloads':5000,'start':'2025-01-01','end':'2025-01-07','package':'react'}
    monkeypatch.setattr(n.public_provider_http,'get',lambda *_:result)
    got=quick_answers.answer('npm downloads: react 2025-01-01 2025-01-07',enable_provider_lookups=True)
    assert '5,000' in got and 'not unique users' in got
    assert 'could not be verified' in quick_answers.answer('npm downloads: react 2025-01-01 2025-01-08',enable_provider_lookups=True)
    assert n.lookup('npm downloads: other 2025-01-01 2025-01-07') is None
