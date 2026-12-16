"""Exact-day Frankfurter blended historical reference rate, not a quote."""
from __future__ import annotations

import math
import re
import time
from datetime import date
from functools import lru_cache

from app import public_provider_http

_BASE = 'https://api.frankfurter.dev/v2/rate/eur/'
_DOC = 'https://frankfurter.dev/'
_CMD = re.compile(r'^(?P<verb>fx reference|سعر صرف مرجعي)\s*:\s*EUR (?P<quote>USD|GBP|CAD) (?P<day>[0-9]{4}-[0-9]{2}-[0-9]{2})$', re.I | re.ASCII)


@lru_cache(maxsize=128)
def _quote(currency: str, stamp: str, window: int) -> float | int:
    row = public_provider_http.get(_BASE + currency.lower(), {'date': stamp})
    if not isinstance(row, dict) or (row.get('date'), row.get('base'), row.get('quote')) != (stamp, 'EUR', currency):
        raise ValueError('No rate for the exact date and pair.')
    value = row.get('rate')
    if type(value) not in (int, float) or not 0 < value < 1000 or not math.isfinite(value):
        raise ValueError('Invalid reference rate.')
    return value


def lookup(text: str) -> str | None:
    if len(text) > 65 or not (m := _CMD.fullmatch(text.strip())):
        return None
    stamp, currency, ar = m['day'], m['quote'].upper(), m['verb'] == 'سعر صرف مرجعي'
    no_data = 'ما قدرت أتأكد من السعر المرجعي بهاد اليوم بالضبط.' if ar else 'No blended reference rate could be verified for that exact date.'
    try:
        day = date.fromisoformat(stamp)
        if not date(1999, 1, 1) <= day < date.today() or day.weekday() >= 5:
            return no_data
        rate = _quote(currency, stamp, int(time.monotonic() // 21600))
    except ValueError:
        return no_data
    note = 'المصدر: Frankfurter. سعر مرجعي تاريخي مجمّع، مو عرض تداول أو سعر بنك.' if ar else 'Source: Frankfurter. Blended historical reference rate, not a live or executable quote.'
    return f'{stamp} | 1 EUR = {rate} {currency}\n{_BASE}{currency.lower()}?date={stamp}\n{note}\n{_DOC}'
