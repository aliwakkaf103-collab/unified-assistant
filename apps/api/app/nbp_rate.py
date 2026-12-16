"""Polish National Bank exact historical Table A mid reference rate."""
from __future__ import annotations

import math
import re
from datetime import date
from functools import lru_cache

from app import public_provider_http

_BASE = 'https://api.nbp.pl/api/exchangerates/rates/a/'
_CMD = re.compile(r'^(?P<verb>nbp rate|سعر صرف بولندي)\s*:\s*(?P<currency>EUR|USD|GBP) (?P<date>[0-9]{4}-[0-9]{2}-[0-9]{2})$', re.I | re.ASCII)


@lru_cache(maxsize=128)
def _verified(currency: str, stamp: str) -> tuple[float | int, str]:
    data = public_provider_http.get(f'{_BASE}{currency.lower()}/{stamp}/', {'format': 'json'})
    if not isinstance(data, dict) or (data.get('table'), data.get('code')) != ('A', currency):
        raise ValueError('NBP series mismatch.')
    rows = data.get('rates')
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(row := rows[0], dict) or row.get('effectiveDate') != stamp:
        raise ValueError('No exact published NBP date.')
    mid, issue = row.get('mid'), row.get('no')
    if type(mid) not in (float, int) or not 0 < mid < 1000 or not math.isfinite(mid):
        raise ValueError('NBP rate unavailable.')
    if not isinstance(issue, str) or not re.fullmatch(r'[0-9]{1,4}/A/NBP/' + stamp[:4], issue):
        raise ValueError('NBP issue unavailable.')
    return mid, issue


def lookup(text: str) -> str | None:
    if len(text) > 55 or not (m := _CMD.fullmatch(text.strip())):
        return None
    currency, stamp, ar = m['currency'].upper(), m['date'], m['verb'] == 'سعر صرف بولندي'
    unavailable = 'ما قدرت أتأكد من السعر المرجعي البولندي لهاد اليوم بالضبط.' if ar else 'The NBP Table A rate could not be verified for that exact date.'
    try:
        day = date.fromisoformat(stamp)
        if not date(2002, 1, 2) <= day < date.today() or day.weekday() >= 5:
            return unavailable
        rate, issue = _verified(currency, stamp)
    except ValueError:
        return unavailable
    note = 'المصدر: Narodowy Bank Polski. سعر وسطي تاريخي، مو عرض تداول.' if ar else 'Source: Narodowy Bank Polski. Historical midpoint, not an executable rate.'
    return f'{stamp} | 1 {currency} = {rate} PLN | {issue}\n{_BASE}{currency.lower()}/{stamp}/?format=json\n{note}\nhttps://www.nbp.pl/'
