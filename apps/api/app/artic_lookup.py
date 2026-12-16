"""Public-domain artwork metadata, without fetching images or descriptions."""
from __future__ import annotations

import re
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://api.artic.edu/api/v1/artworks/'
_FIELDS = 'id,title,artist_title,date_display,is_public_domain'
_COMMAND = re.compile(r'^(?P<verb>aic artwork|قطعة معهد شيكاغو للفنون)\s*:\s*(?P<id>[1-9][0-9]{0,8})$', re.I)


@lru_cache(maxsize=128)
def _record(ident: int) -> tuple[str, str, str]:
    payload = public_provider_http.get(f'{_BASE}{ident}', {'fields': _FIELDS})
    row = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(row, dict) or type(row.get('id')) is not int or row['id'] != ident or row.get('is_public_domain') is not True:
        raise ValueError('No verified public-domain record.')
    values = [safe_provider_label(value, limit) if isinstance(value := row.get(key), str) else ''
              for key, limit in (('title', 160), ('artist_title', 100), ('date_display', 75))]
    title, artist, date = (value.replace(chr(8212), '-') for value in values)
    if not title:
        raise ValueError('Title unavailable.')
    return title, artist, date


def lookup(text: str) -> str | None:
    if len(text) > 75 or not (m := _COMMAND.fullmatch(text.strip())):
        return None
    ident = int(m['id'])
    ar = m['verb'] == 'قطعة معهد شيكاغو للفنون'
    try:
        title, artist, date = _record(ident)
    except ValueError:
        return 'ما قدرت أتأكد من سجل قطعة بالملكية العامة لهالرقم.' if ar else 'A public-domain artwork record could not be verified for that ID.'
    note = 'المصدر: معهد شيكاغو للفنون. معلومات الفهرس فقط.' if ar else 'Source: Art Institute of Chicago. Catalog metadata only.'
    return '\n'.join([' | '.join(filter(None, (title, artist, date))), f'{_BASE}{ident}?fields={_FIELDS}', note])
