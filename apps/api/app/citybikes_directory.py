"""CityBikes network directory reference, never availability or trip advice."""
from __future__ import annotations

import re
import time
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://api.citybik.es/v2/networks/'
_HOME = 'https://citybik.es/'
_CMD = re.compile(r'^(?P<verb>bike share network|شبكة دراجات عامة)\s*:\s*(?P<id>bixi-toronto|divvy|mobibikes)$', re.I | re.ASCII)


@lru_cache(maxsize=9)
def _name(ident: str, window: int) -> str:
    response = public_provider_http.get(_BASE + ident, {'fields': 'id,name'})
    row = response.get('network') if isinstance(response, dict) else None
    if not isinstance(row, dict) or row.get('id') != ident:
        raise ValueError('No exact CityBikes network identity.')
    name = row.get('name')
    if not isinstance(name, str) or not (name := safe_provider_label(name, 115)):
        raise ValueError('Network name not verified.')
    return name


def lookup(text: str) -> str | None:
    if len(text) > 52 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, ar = m['id'].lower(), m['verb'] == 'شبكة دراجات عامة'
    try:
        name = _name(ident, int(time.monotonic() // 3600))
    except ValueError:
        return 'ما قدرت أتأكد من سجل هالشبكة بدليل CityBikes.' if ar else 'A matching CityBikes network directory record could not be verified.'
    note = 'المصدر: CityBikes. دليل الشبكات فقط، مو توفر دراجات.' if ar else 'Source: CityBikes. Network directory only, not bike availability.'
    return f'{name} ({ident})\n{_BASE}{ident}?fields=id,name\n{note}\n{_HOME}'
