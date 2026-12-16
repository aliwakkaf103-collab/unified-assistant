"""Read-only Internet Archive item metadata; never downloads item files."""
from __future__ import annotations

import re

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_COMMAND = re.compile(r'^(?P<verb>archive item|عنصر الأرشيف)\s*:\s*(?P<id>[A-Za-z0-9_][A-Za-z0-9_.-]{1,79})$', re.I)
_BASE = 'https://archive.org'


def lookup(text: str) -> str | None:
    if len(text) > 110 or not (m := _COMMAND.fullmatch(text.strip())):
        return None
    ar, ident = m['verb'] == 'عنصر الأرشيف', m['id']
    failure = 'ما قدرت أتأكد من سجل العنصر بأرشيف الإنترنت.' if ar else 'The Internet Archive item metadata could not be verified.'
    try:
        data = public_provider_http.get(f'{_BASE}/metadata/{ident}/metadata', {})
    except ValueError:
        return failure
    row = data.get('result') if isinstance(data, dict) else None
    if not isinstance(row, dict) or row.get('identifier') != ident:
        return failure
    title = row.get('title')
    title = safe_provider_label(title, 150) if isinstance(title, str) else ''
    if not title:
        return failure
    return f'{title}\n{_BASE}/details/{ident}\n' + ('المصدر: Internet Archive، سجل فهرسة فقط.' if ar else 'Source: Internet Archive, catalog metadata only.')
