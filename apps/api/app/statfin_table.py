"""Statistics Finland catalog title for exact table IDs in selected topics."""
from __future__ import annotations

import re
import time
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://pxdata.stat.fi/PxWeb/api/v1/en/StatFin/'
_DOC = 'https://stat.fi/en/services/statistical-data-services/open-data-and-interfaces'
_CMD = re.compile(r'^(?P<verb>statfin table|جدول إحصاء فنلندي)\s*:\s*(?P<topic>synt|tjt|ntp) (?P<id>[a-z0-9]{4}[.]px)$', re.I | re.ASCII)


@lru_cache(maxsize=12)
def _list(topic: str, window: int) -> tuple[dict, ...]:
    result = public_provider_http.get(f'{_BASE}{topic}/', {})
    if not isinstance(result, list) or not 1 <= len(result) <= 400:
        raise ValueError('StatFin topic metadata unavailable.')
    return tuple(row for row in result if isinstance(row, dict))


def lookup(text: str) -> str | None:
    if len(text) > 60 or not (m := _CMD.fullmatch(text.strip())):
        return None
    topic, ident, ar = m['topic'].lower(), m['id'].lower(), m['verb'] == 'جدول إحصاء فنلندي'
    unavailable = 'ما قدرت أتأكد من سجل جدول فنلندي مطابق.' if ar else 'A matching Statistics Finland table catalog record could not be verified.'
    try:
        matches = [row for row in _list(topic, int(time.monotonic() // 3600)) if row.get('id') == ident and row.get('type') == 't']
        title = matches[0].get('text') if len(matches) == 1 else None
        if not isinstance(title, str) or not (title := safe_provider_label(title, 165)):
            return unavailable
    except ValueError:
        return unavailable
    return f'{title} ({topic}/{ident})\n{_BASE}{topic}/\nSource: Statistics Finland, StatFin. CC BY 4.0. Catalog metadata only.\n{_DOC}'
