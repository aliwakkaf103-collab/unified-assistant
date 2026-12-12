"""Statistics Netherlands StatLine exact catalog title, not observations."""
from __future__ import annotations

import re
import time
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://opendata.cbs.nl/ODataApi/OData/'
_DOC = 'https://www.cbs.nl/nl-nl/onze-diensten/open-data/statline-als-open-data'
_CMD = re.compile(r'^(?P<verb>cbs table|جدول إحصاء هولندي)\s*:\s*(?P<id>[0-9]{5}(?:ned|eng))$', re.I | re.ASCII)


@lru_cache(maxsize=128)
def _info(ident: str, window: int) -> str:
    data = public_provider_http.get(f'{_BASE}{ident}/TableInfos', {'$select':'Title,Identifier'})
    rows = data.get('value') if isinstance(data, dict) else None
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(row := rows[0], dict) or row.get('Identifier') != ident:
        raise ValueError('No exact CBS table entry.')
    title = row.get('Title')
    if not isinstance(title, str) or not (title := safe_provider_label(title, 170)):
        raise ValueError('CBS table title unavailable.')
    return title


def lookup(text: str) -> str | None:
    if len(text) > 52 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, ar = m['id'].lower(), m['verb'] == 'جدول إحصاء هولندي'
    try:
        title = _info(ident, int(time.monotonic() // 3600))
    except ValueError:
        return 'ما قدرت أتأكد من سجل جدول مطابق في StatLine.' if ar else 'A matching Statistics Netherlands table record could not be verified.'
    return f'{title} ({ident})\n{_DOC}\nSource: Statistics Netherlands (CBS), StatLine. Catalog metadata only.'
