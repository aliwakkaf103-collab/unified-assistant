"""Statistics Denmark StatBank catalog title and unit, without observations."""
from __future__ import annotations

import re
import time
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://api.statbank.dk/v1/tableinfo/'
_CMD = re.compile(r'^(?P<verb>dk statbank table|جدول إحصاء دنماركي)\s*:\s*(?P<id>[A-Z][A-Z0-9]{1,11})$', re.I | re.ASCII)


@lru_cache(maxsize=128)
def _catalog(ident: str, window: int) -> tuple[str, str]:
    result = public_provider_http.get(_BASE + ident, {'format': 'JSON', 'lang': 'en'})
    if not isinstance(result, dict) or result.get('id') != ident or result.get('active') is not True:
        raise ValueError('No exact active StatBank listing.')
    title, unit = (safe_provider_label(v, limit) if isinstance(v := result.get(k), str) else ''
                   for k, limit in (('text', 155), ('unit', 55)))
    if not title:
        raise ValueError('StatBank table title unavailable.')
    return title, unit


def lookup(text: str) -> str | None:
    if len(text) > 65 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, ar = m['id'].upper(), m['verb'] == 'جدول إحصاء دنماركي'
    try:
        title, unit = _catalog(ident, int(time.monotonic() // 3600))
    except ValueError:
        return 'ما قدرت أتأكد من سجل جدول مطابق من StatBank.' if ar else 'A matching active StatBank table record could not be verified.'
    units = (f'\n{("الوحدة المسجلة" if ar else "Listed unit")}: {unit}') if unit else ''
    return f'{title} ({ident}){units}\n{_BASE}{ident}?format=JSON&lang=en\nSource: Statistics Denmark, StatBank. Catalog metadata only.'
