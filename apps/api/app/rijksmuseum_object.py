"""Rijksmuseum preferred Dutch object title by PID, no images or documents."""
from __future__ import annotations

import re
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://data.rijksmuseum.nl/'
_PID = 'https://id.rijksmuseum.nl/'
_DUTCH = 'http://vocab.getty.edu/aat/300388256'
_PREFERRED = 'http://vocab.getty.edu/aat/300404670'
_CMD = re.compile(r'^(?P<verb>rijks object|قطعة متحف ريكز)\s*:\s*(?P<id>[1-9][0-9]{6,9})$', re.I | re.ASCII)


def _has(items, code: str) -> bool:
    return isinstance(items, list) and any(isinstance(item, dict) and item.get('id') == code for item in items)


@lru_cache(maxsize=128)
def _object(ident: str) -> str:
    data = public_provider_http.get(_BASE + ident, {'_profile': 'la-framed', '_mediatype': 'application/ld+json'})
    if not isinstance(data, dict) or data.get('id') != _PID + ident or data.get('type') != 'HumanMadeObject':
        raise ValueError('Not the exact Rijksmuseum object.')
    rows = data.get('identified_by')
    if not isinstance(rows, list) or len(rows) > 150:
        raise ValueError('Rijksmuseum names unavailable.')
    titles = [row.get('content') for row in rows if isinstance(row, dict) and row.get('type') == 'Name' and
              _has(row.get('language'), _DUTCH) and _has(row.get('classified_as'), _PREFERRED)]
    if len(titles) != 1 or not isinstance(title := titles[0], str) or not (title := safe_provider_label(title, 170)):
        raise ValueError('Rijksmuseum preferred Dutch title unavailable.')
    return title


def lookup(text: str) -> str | None:
    if len(text) > 50 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, ar = m['id'], m['verb'] == 'قطعة متحف ريكز'
    try:
        title = _object(ident)
    except ValueError:
        return 'ما قدرت أتأكد من عنوان هالقطعة بسجل المتحف.' if ar else 'A matching Rijksmuseum preferred Dutch title could not be verified.'
    return f'{title} ({ident})\n{_PID}{ident}\nSource: Rijksmuseum. Dutch catalog title only.'
