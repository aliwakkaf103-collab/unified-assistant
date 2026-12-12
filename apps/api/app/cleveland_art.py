"""Cleveland Museum of Art CC0 records by exact accession number."""
from __future__ import annotations

import re
from functools import lru_cache
from urllib.parse import urlencode

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_API = 'https://openaccess-api.clevelandart.org/api/artworks/'
_CMD = re.compile(r'^(?P<verb>cma accession|قطعة متحف كليفلاند)\s*:\s*(?P<id>[0-9]{4}[.][0-9]{1,6})$', re.I)


@lru_cache(maxsize=128)
def _record(accession: str) -> tuple[str, str]:
    payload = public_provider_http.get(_API, {'accession_number': accession, 'limit': 2, 'cc0': 1})
    rows = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(row := rows[0], dict):
        raise ValueError('No single accession result.')
    if row.get('accession_number') != accession or row.get('share_license_status') != 'CC0':
        raise ValueError('No matching CC0 accession record.')
    title, date = row.get('title'), row.get('creation_date')
    if not isinstance(title, str) or not (title := safe_provider_label(title, 150)):
        raise ValueError('No title.')
    return title, safe_provider_label(date, 90) if isinstance(date, str) else ''


def lookup(text: str) -> str | None:
    if len(text) > 55 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, ar = m['id'], m['verb'] == 'قطعة متحف كليفلاند'
    try:
        title, date = _record(ident)
    except ValueError:
        return 'ما قدرت أتأكد من سجل CC0 مطابق بالمتحف.' if ar else 'An exact CC0 artwork record could not be verified.'
    label = title + (f' | {date}' if date else '')
    note = 'المصدر: Cleveland Museum of Art. معلومات الفهرس فقط.' if ar else 'Source: Cleveland Museum of Art. CC0 catalog metadata only.'
    return f'{label} ({ident})\n{_API}?{urlencode({"accession_number": ident, "limit": 2, "cc0": 1})}\n{note}'
