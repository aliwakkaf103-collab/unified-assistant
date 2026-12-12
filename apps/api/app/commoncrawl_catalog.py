"""Common Crawl collection dates only; never queries a URL or opens archive data."""
from __future__ import annotations

import re
import time
from datetime import datetime
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_ENDPOINT = 'https://index.commoncrawl.org/collinfo.json'
_DOC = 'https://data.commoncrawl.org/cc-index/collections/index.html'
_CMD = re.compile(r'^(?P<verb>crawl catalog|أرشيف كومون كرول)\s*:\s*(?P<id>CC-MAIN-20[0-9]{2}-[0-9]{2})$', re.I | re.ASCII)


@lru_cache(maxsize=2)
def _calendar(window: int) -> tuple[dict, ...]:
    result = public_provider_http.get(_ENDPOINT, {})
    if not isinstance(result, list) or not 1 <= len(result) <= 600:
        raise ValueError('Common Crawl catalog unavailable.')
    return tuple(row for row in result if isinstance(row, dict))


def _day(value) -> datetime:
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}', value):
        raise ValueError('Catalog date unavailable.')
    return datetime.fromisoformat(value)


def lookup(text: str) -> str | None:
    if len(text) > 65 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, ar = m['id'].upper(), m['verb'] == 'أرشيف كومون كرول'
    unavailable = 'ما قدرت أتأكد من سجل الأرشيف المطابق.' if ar else 'An exact Common Crawl collection record could not be verified.'
    try:
        matches = [row for row in _calendar(int(time.monotonic() // 14400)) if row.get('id') == ident]
        if len(matches) != 1 or not isinstance(name := matches[0].get('name'), str) or not (name := safe_provider_label(name, 110)):
            return unavailable
        start, end = (_day(matches[0].get(k)) for k in ('from', 'to'))
        if start > end:
            return unavailable
    except ValueError:
        return unavailable
    return f'{name} ({ident}) | {start.date().isoformat()} to {end.date().isoformat()}\n{_DOC}\nSource: Common Crawl collection catalog. No archived pages searched.'
