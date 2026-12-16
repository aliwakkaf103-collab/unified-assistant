"""IANA canonical geographic timezone record from a pinned zone1970 table."""
from __future__ import annotations

import re
from functools import lru_cache

from app import public_provider_http

_VERSION = '2026f'
_URL = f'https://data.iana.org/time-zones/tzdb-{_VERSION}/zone1970.tab'
_DOC = 'https://www.iana.org/time-zones'
_ZONE = r'[A-Za-z][A-Za-z0-9_+-]{0,37}(?:/[A-Za-z][A-Za-z0-9_+-]{0,37}){1,2}'
_CMD = re.compile(r'^(?P<verb>iana zone|منطقة iana)\s*:\s*(?P<zone>' + _ZONE + r')$', re.I)


@lru_cache(maxsize=1)
def _table() -> dict[str, tuple[str, ...]]:
    body = public_provider_http.get(_URL, {}, text=True)
    if not isinstance(body, str) or not 1 <= len(body) <= 30_000:
        raise ValueError('IANA zone table unavailable.')
    rows = {}
    for row in body.splitlines():
        if not row or row.startswith('#'):
            continue
        cols = row.split('\t', 3)
        if len(cols) < 3:
            raise ValueError('IANA zone row malformed.')
        country, _, zone = cols[:3]
        if not re.fullmatch(r'[A-Z]{2}(?:,[A-Z]{2}){0,40}', country) or not re.fullmatch(_ZONE, zone) or zone in rows:
            raise ValueError('IANA zone row invalid.')
        rows[zone] = tuple(country.split(','))
    return rows


def lookup(text: str) -> str | None:
    if len(text) > 120 or not (m := _CMD.fullmatch(text.strip())):
        return None
    zone, ar = m['zone'], m['verb'].lower() == 'منطقة iana'
    unavailable = 'ما قدرت أتأكد من اسم هالمنطقة بجدول IANA المحدد.' if ar else 'No exact geographic zone could be verified in the pinned IANA table.'
    try:
        countries = _table().get(zone)
    except ValueError:
        return unavailable
    if not countries:
        return unavailable
    note = 'رموز البلدان المسجلة، مو فرق التوقيت الحالي.' if ar else 'Listed country codes, not a current UTC offset.'
    return f'{zone} | {", ".join(countries)}\n{note}\nSource: IANA tzdb {_VERSION}\n{_URL}\n{_DOC}'
