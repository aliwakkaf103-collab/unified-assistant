import pytest

from app import quick_answers, uk_bank_holiday as h


@pytest.fixture(autouse=True)
def clean_cache():
    h._calendar.cache_clear()
    yield
    h._calendar.cache_clear()


def test_exact_region_date_and_substitute_day(monkeypatch):
    calls = []
    monkeypatch.setattr(h.time, 'monotonic', lambda: 3600)
    entries = {'scotland': {'division': 'scotland', 'events': [{'date': '2026-12-28', 'title': 'Boxing Day', 'notes': 'Substitute day'}]},
               'northern-ireland': {'division': 'scotland', 'events': [{'date': '2026-12-28', 'title': 'Do not display'}]}}
    monkeypatch.setattr(h.public_provider_http, 'get', lambda url, p: calls.append((url, p)) or entries)
    got = quick_answers.answer('uk bank holiday: scotland 2026-12-28', enable_provider_lookups=True)
    assert 'Scotland: Boxing Day (Substitute day)' in got and 'Open Government Licence' in got
    assert 'date' in h.lookup('uk bank holiday: northern-ireland 2026-12-28')
    assert 'could not be verified' in h.lookup('uk bank holiday: scotland 2026-12-29')
    assert h.lookup('uk bank holiday: scotland 2026-12-28?x=1') is None
    assert calls == [(h._API, {})]


def test_invalid_day_no_lookup(monkeypatch):
    def unexpectedly_called(*args):
        raise AssertionError('looked up an invalid civil date')
    monkeypatch.setattr(h.public_provider_http, 'get', unexpectedly_called)
    assert 'could not be verified' in h.lookup('uk bank holiday: scotland 2026-02-31')
