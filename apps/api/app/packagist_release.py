"""Packagist tagged-version publication dates, without code or dependency metadata."""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from functools import lru_cache

from app import public_provider_http

_API = 'https://repo.packagist.org/p2/'
_DOC = 'https://packagist.org/apidoc'
_CMD = re.compile(r'^(?P<verb>packagist release|إصدار packagist)\s*:\s*(?P<id>monolog/monolog) (?P<ver>[0-9]{1,4}(?:[.][0-9]{1,4}){2})$', re.I | re.ASCII)


@lru_cache(maxsize=2)
def _tags(pkg: str, window: int) -> tuple[dict, ...]:
    body = public_provider_http.get(f'{_API}{pkg}.json', {})
    items = body.get('packages') if isinstance(body, dict) and body.get('minified') == 'composer/2.0' else None
    tags = items.get(pkg) if isinstance(items, dict) else None
    if not isinstance(tags, list) or not 1 <= len(tags) <= 800:
        raise ValueError('Unverified package catalog.')
    return tuple(row for row in tags if isinstance(row, dict))


def _created(pkg: str, ver: str) -> str:
    rows = [row for row in _tags(pkg, int(time.monotonic() // 3600)) if row.get('version') == ver]
    if len(rows) != 1 or rows[0].get('version_normalized') != ver + '.0':
        raise ValueError('No explicit exact tagged release.')
    # Minified metadata may omit fields inherited from previous rows. Never infer a date.
    raw = rows[0].get('published-time')
    if not isinstance(raw, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[.][0-9]{1,6})?[+]00:00', raw):
        raise ValueError('No explicit registry publication date.')
    stamp = datetime.fromisoformat(raw)
    if stamp > datetime.now(timezone.utc):
        raise ValueError('Publication date not verified.')
    return stamp.date().isoformat()


def lookup(text: str) -> str | None:
    if len(text) > 73 or not (m := _CMD.fullmatch(text.strip())):
        return None
    pkg, ver, ar = m['id'].lower(), m['ver'], m['verb'].lower() == 'إصدار packagist'
    try:
        day = _created(pkg, ver)
    except ValueError:
        return 'ما قدرت أتأكد من تاريخ نشر النسخة في Packagist.' if ar else 'The exact Packagist tagged release publication date could not be verified.'
    label = 'تاريخ النشر في السجل' if ar else 'Registry publication date'
    return f'{pkg} {ver} | {label}: {day} UTC\n{_DOC}\nSource: Packagist. Metadata only, not a security assessment.'
