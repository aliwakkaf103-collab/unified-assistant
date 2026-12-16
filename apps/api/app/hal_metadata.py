"""Bibliographic title and marked production year for an exact HAL archive ID."""
from __future__ import annotations

import re
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_API = 'https://api.hal.science/search/'
_FIELDS = 'halId_s,title_s,producedDateY_i'
_CMD = re.compile(r'^(?P<verb>hal record|سجل hal)\s*:\s*(?P<id>hal-[0-9]{8})$', re.I | re.ASCII)


@lru_cache(maxsize=128)
def _bib(ident: str) -> tuple[str, int]:
    response = public_provider_http.get(_API, {'q': f'halId_s:"{ident}"', 'fl': _FIELDS, 'rows': 2, 'wt': 'json'})
    body = response.get('response') if isinstance(response, dict) else None
    if not isinstance(body, dict) or body.get('numFoundExact') is not True or type(body.get('numFound')) is not int or body['numFound'] != 1:
        raise ValueError('No unique exact HAL match.')
    rows = body.get('docs')
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(row := rows[0], dict) or row.get('halId_s') != ident:
        raise ValueError('HAL response mismatch.')
    titles, year = row.get('title_s'), row.get('producedDateY_i')
    if not isinstance(titles, list) or not titles or not isinstance(title := titles[0], str) or not (title := safe_provider_label(title, 200)):
        raise ValueError('No HAL title available.')
    if type(year) is not int or not 1000 <= year <= 2999:
        raise ValueError('HAL year unavailable.')
    return title, year


def lookup(text: str) -> str | None:
    if len(text) > 45 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, ar = m['id'].lower(), m['verb'].lower() == 'سجل hal'
    try:
        title, year = _bib(ident)
    except ValueError:
        return 'ما قدرت أتأكد من سجل مطابق في HAL.' if ar else 'A matching HAL archive record could not be verified.'
    label = 'سنة الإنتاج المسجلة' if ar else 'Cataloged production year'
    return f'{title}\n{label}: {year}\nhttps://hal.science/{ident}\nSource: HAL open archive. Bibliographic metadata only.'
