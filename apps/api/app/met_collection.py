"""Public-domain Met collection metadata by explicit object number."""
from __future__ import annotations

import re

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_COMMAND = re.compile(r'^(?P<verb>met object|قطعة متحف المتروبوليتان)\s*:?\s*(?P<id>[1-9][0-9]{0,8})$', re.I)
_BASE = 'https://collectionapi.metmuseum.org/public/collection/v1/objects/'


def lookup(text: str) -> str | None:
    if len(text) > 70 or not (m := _COMMAND.fullmatch(text.strip())):
        return None
    ar = m['verb'] == 'قطعة متحف المتروبوليتان'
    ident = int(m['id'])
    unavailable = 'ما قدرت أتأكد من سجل القطعة بالمتحف.' if ar else 'The Met object record could not be verified.'
    try:
        row = public_provider_http.get(_BASE + str(ident), {})
    except ValueError:
        return unavailable
    if not isinstance(row, dict) or row.get('objectID') != ident or row.get('isPublicDomain') is not True:
        return unavailable
    title = row.get('title')
    if not isinstance(title, str) or not (title := _plain(title, 180)):
        return unavailable
    artist = row.get('artistDisplayName')
    artist = _plain(artist, 110) if isinstance(artist, str) else ''
    return '\n'.join([title, *([artist] if artist else []), f'https://www.metmuseum.org/art/collection/search/{ident}', 'المصدر: متحف المتروبوليتان' if ar else 'Source: The Met'])


def _plain(value: str, limit: int) -> str:
    return safe_provider_label(value, limit)
