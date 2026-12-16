"""NYC Open Data published table title by exact dataset ID, no row retrieval."""
from __future__ import annotations

import re
import time
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://data.cityofnewyork.us/api/views/'
_CMD = re.compile(r'^(?P<verb>nyc dataset|بيانات مدينة نيويورك)\s*:\s*(?P<id>[a-z0-9]{4}-[a-z0-9]{4})$', re.I | re.ASCII)


@lru_cache(maxsize=100)
def _view(ident: str, window: int) -> str:
    data = public_provider_http.get(f'{_BASE}{ident}.json', {})
    if (not isinstance(data, dict) or data.get('id') != ident or data.get('publicationStage') != 'published' or
            data.get('viewType') != 'tabular'):
        raise ValueError('No matching published public table.')
    title = data.get('name')
    if not isinstance(title, str) or not (title := safe_provider_label(title, 160)):
        raise ValueError('Dataset title unavailable.')
    return title


def lookup(text: str) -> str | None:
    if len(text) > 55 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, ar = m['id'].lower(), m['verb'] == 'بيانات مدينة نيويورك'
    try:
        title = _view(ident, int(time.monotonic() // 1800))
    except ValueError:
        return 'ما قدرت أتأكد من سجل جدول منشور بهاد الرقم.' if ar else 'A matching NYC Open Data published table could not be verified.'
    note = 'المصدر: NYC Open Data. عنوان الفهرس فقط.' if ar else 'Source: NYC Open Data. Catalog title only, not dataset rows or freshness.'
    return f'{title} ({ident})\n{_BASE}{ident}.json\n{note}'
