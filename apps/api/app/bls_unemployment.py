"""Exact-month U.S. national unemployment from a fixed, recent BLS series."""
from __future__ import annotations

import re
import threading
import time
from datetime import date

from app import public_provider_http

_SERIES = 'LNS14000000'
_API = f'https://api.bls.gov/publicAPI/v1/timeseries/data/{_SERIES}'
_SOURCE = f'https://data.bls.gov/timeseries/{_SERIES}'
_CMD = re.compile(r'^(?P<verb>us unemployment rate|بطالة أمريكا)\s*:\s*(?P<month>[0-9]{4}-[0-9]{2})$', re.I)
_LOCK = threading.Lock()
_NEXT_FETCH = 0.0
_RATES: dict[str, str] = {}


def _parse(payload) -> dict[str, str]:
    if not isinstance(payload, dict) or payload.get('status') != 'REQUEST_SUCCEEDED':
        raise ValueError('BLS status unavailable.')
    result = payload.get('Results')
    if isinstance(result, list) and len(result) == 1:
        result = result[0]
    series = result.get('series') if isinstance(result, dict) else None
    if not isinstance(series, list) or len(series) != 1 or not isinstance(series[0], dict) or series[0].get('seriesID') != _SERIES:
        raise ValueError('BLS series mismatch.')
    data = series[0].get('data')
    if not isinstance(data, list) or not 1 <= len(data) <= 60:
        raise ValueError('BLS data shape invalid.')
    rates = {}
    for row in data:
        if not isinstance(row, dict):
            continue
        year, period, value = (row.get(k) for k in ('year', 'period', 'value'))
        if not all(isinstance(v, str) for v in (year, period, value)):
            continue
        if not re.fullmatch(r'[0-9]{4}', year) or not re.fullmatch(r'M(0[1-9]|1[0-2])', period):
            continue
        month = f'{year}-{period[1:]}'
        if value == "-":  # BLS reports missing monthly observations as a dash.
            continue
        if not re.fullmatch(r'(?:[0-9]{1,2}(?:\.[0-9])?|100(?:\.0)?)', value) or month in rates:
            raise ValueError('BLS rate or month invalid.')
        rates[month] = value
    return rates


def _rate(month: str) -> str | None:
    global _NEXT_FETCH, _RATES
    with _LOCK:
        now = time.monotonic()
        if now >= _NEXT_FETCH:
            # BLS allows only 25 anonymous requests/day. Limit attempts, including failures.
            _NEXT_FETCH = now + 7200
            _RATES = {}
            _RATES = _parse(public_provider_http.get(_API, {}))
        return _RATES.get(month)


def lookup(text: str) -> str | None:
    if len(text) > 55 or not (match := _CMD.fullmatch(text.strip())):
        return None
    stamp, ar = match['month'], match['verb'] == 'بطالة أمريكا'
    unavailable = 'ما قدرت أتأكد من نسبة البطالة الأمريكية لهالشهر من BLS.' if ar else 'BLS did not provide a verified U.S. unemployment rate for that month.'
    try:
        month = date.fromisoformat(stamp + '-01')
        today = date.today()
        if month >= today.replace(day=1) or month.year < today.year - 2 or (value := _rate(stamp)) is None:
            return unavailable
    except ValueError:
        return unavailable
    label = 'البطالة الأمريكية، معدّلة موسمياً' if ar else 'U.S. national unemployment rate, seasonally adjusted'
    source = 'المصدر: مكتب إحصاءات العمل الأمريكي (BLS)' if ar else 'Source: U.S. Bureau of Labor Statistics (BLS)'
    return f'{stamp} | {label}: {value}%\n{_SOURCE}\n{source}'
