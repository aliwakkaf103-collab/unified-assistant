from datetime import date

import pytest

from app import bls_unemployment as bls, quick_answers


class FixedDate(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 12)


def payload(rows):
    return {'status': 'REQUEST_SUCCEEDED', 'Results': {'series': [{'seriesID': bls._SERIES, 'data': rows}]}}


def test_recent_exact_and_cached(monkeypatch):
    monkeypatch.setattr(bls, 'date', FixedDate)
    monkeypatch.setattr(bls, '_NEXT_FETCH', 0.0)
    monkeypatch.setattr(bls, '_RATES', {})
    calls = []
    rows = [{'year': '2025', 'period': 'M06', 'value': '4.1'}, {'year': '2025', 'period': 'M13', 'value': '4.2'}, {'year': '2025', 'period': 'M05', 'value': '-'}]
    monkeypatch.setattr(bls.public_provider_http, 'get', lambda u, p: calls.append((u, p)) or payload(rows))
    assert '4.1%' in quick_answers.answer('us unemployment rate: 2025-06', enable_provider_lookups=True)
    assert 'معدّلة موسمياً' in bls.lookup('بطالة أمريكا: 2025-06')
    for stamp in ('2025-05', '2025-13', '2026-12', '1910-01'):
        assert 'did not provide' in bls.lookup(f'us unemployment rate: {stamp}')
    assert bls.lookup('us unemployment rate: 2025-06?extra') is None
    assert calls == [(bls._API, {})]


def test_bad_payloads():
    row = {'year': '2025', 'period': 'M06', 'value': '4.1'}
    for data in ({'status': 'REQUEST_NOT_PROCESSED'}, payload([row, row]), payload([dict(row, value='100.1')])):
        with pytest.raises(ValueError):
            bls._parse(data)


def test_failed_attempt_is_also_cooled_down(monkeypatch):
    monkeypatch.setattr(bls, 'date', FixedDate)
    monkeypatch.setattr(bls, '_NEXT_FETCH', 0.0)
    monkeypatch.setattr(bls, '_RATES', {})
    calls = []

    def unavailable(*args):
        calls.append(args)
        raise ValueError('provider unavailable')

    monkeypatch.setattr(bls.public_provider_http, 'get', unavailable)
    for _ in range(2):
        assert 'did not provide' in bls.lookup('us unemployment rate: 2025-06')
    assert len(calls) == 1
