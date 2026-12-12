"""W3C specification catalog title by exact known shortname."""
from __future__ import annotations

import re
import time
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://api.w3.org/specifications/'
_SHORT = {'wcag22': 'WCAG22', 'wai-aria-1.2': 'wai-aria-1.2', 'svg2': 'SVG2'}
_CMD = re.compile(r'^(?P<verb>w3c spec|مواصفة w3c)\s*:\s*(?P<id>wcag22|wai-aria-1[.]2|svg2)$', re.I | re.ASCII)


@lru_cache(maxsize=12)
def _catalog(ident: str, window: int) -> str:
    body = public_provider_http.get(_BASE + ident, {})
    if not isinstance(body, dict) or body.get('shortname') != ident:
        raise ValueError('Unexpected W3C shortname.')
    title = body.get('title')
    if not isinstance(title, str) or not (title := safe_provider_label(title, 170)):
        raise ValueError('W3C title unavailable.')
    return title


def lookup(text: str) -> str | None:
    if len(text) > 50 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, ar = _SHORT[m['id'].lower()], m['verb'].lower() == 'مواصفة w3c'
    try:
        title = _catalog(ident, int(time.monotonic() // 3600))
    except ValueError:
        return 'ما قدرت أتأكد من سجل المواصفة على W3C.' if ar else 'A matching W3C specification catalog entry could not be verified.'
    return f'{title} ({ident})\n{_BASE}{ident}\nSource: W3C. Catalog title only, not a conformance assessment.'
