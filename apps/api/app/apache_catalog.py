"""Apache Software Foundation public catalog metadata by fixed project key."""
from __future__ import annotations

import re
import time
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://projects.apache.org/json/projects/'
_KNOWN = {'commons-lang': ('Apache Commons Lang', 'commons')}
_CMD = re.compile(r'^(?P<verb>apache project|مشروع apache)\s*:\s*(?P<id>commons-lang)$', re.I | re.ASCII)


@lru_cache(maxsize=4)
def _catalog(ident: str, window: int) -> tuple[str, ...]:
    row = public_provider_http.get(f'{_BASE}{ident}.json', {})
    if (not isinstance(row, dict) or (row.get('name'), row.get('pmc')) != _KNOWN[ident] or
            row.get('source') != 'release-catalog' or row.get('status') != 'active'):
        raise ValueError('No exact active Apache catalog record.')
    langs = row.get('programming-language')
    if not isinstance(langs, list) or not 1 <= len(langs) <= 10:
        raise ValueError('No Apache language metadata.')
    names = tuple(safe_provider_label(v, 38) for v in langs if isinstance(v, str))
    if not names or not all(names):
        raise ValueError('Apache language metadata unavailable.')
    return names


def lookup(text: str) -> str | None:
    if len(text) > 50 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, ar = m['id'].lower(), m['verb'].lower() == 'مشروع apache'
    try:
        langs = _catalog(ident, int(time.monotonic() // 3600))
    except ValueError:
        return 'ما قدرت أتأكد من سجل المشروع بدليل Apache.' if ar else 'A matching public Apache project catalog record could not be verified.'
    label = 'اللغات المسجلة' if ar else 'Listed languages'
    return f'{_KNOWN[ident][0]} | {label}: {", ".join(langs)}\n{_BASE}{ident}.json\nSource: Apache Software Foundation Projects Directory.'
