"""Getty Art & Architecture Thesaurus exact concept label."""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_API = 'https://data.getty.edu/vocab/aat/'
_CMD = re.compile(r'^(?P<verb>getty aat|مصطلح getty aat)\s*:\s*(?P<id>300[0-9]{6})$', re.I | re.ASCII)


@lru_cache(maxsize=128)
def _label(ident: str, window: int) -> tuple[str, str]:
    result = public_provider_http.get(_API + ident, {})
    if not isinstance(result, dict) or result.get('id') != _API + ident or result.get('type') != 'Type':
        raise ValueError('No exact Getty AAT concept.')
    name = result.get('_label')
    if not isinstance(name, str) or not (name := safe_provider_label(name, 170)):
        raise ValueError('Getty AAT label unavailable.')
    return name, datetime.now(timezone.utc).date().isoformat()


def lookup(text: str) -> str | None:
    if len(text) > 55 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, ar = m['id'], m['verb'].lower() == 'مصطلح getty aat'
    try:
        name, accessed = _label(ident, int(time.monotonic() // 3600))
    except ValueError:
        return 'ما قدرت أتأكد من المصطلح من قاموس Getty.' if ar else 'A matching Getty Art & Architecture Thesaurus concept could not be verified.'
    return f'{name} ({ident})\n{_API}{ident}\nSource: Getty Art & Architecture Thesaurus (CC0), consulted {accessed} UTC.'
