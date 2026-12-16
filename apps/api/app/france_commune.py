"""French administrative commune by exact INSEE code, no address search."""
from __future__ import annotations

import re
import time
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://geo.api.gouv.fr/communes/'
_DOC = 'https://geo.api.gouv.fr/decoupage-administratif/communes'
_CODE = r'(?:[0-9]{5}|2[AB][0-9]{3})'
_CMD = re.compile(r'^(?P<verb>fr commune|بلدية فرنسية)\s*:\s*(?P<id>' + _CODE + r')$', re.I | re.ASCII)


@lru_cache(maxsize=128)
def _area(ident: str, window: int) -> tuple[str, str, str]:
    data = public_provider_http.get(_BASE + ident, {'fields': 'code,nom,departement,region'})
    if not isinstance(data, dict) or data.get('code') != ident:
        raise ValueError('No exact commune match.')
    children = (data.get('departement'), data.get('region'))
    raw = (data.get('nom'), *(obj.get('nom') if isinstance(obj, dict) else None for obj in children))
    fields = tuple(safe_provider_label(value, 120) if isinstance(value, str) else '' for value in raw)
    if not fields[0]:
        raise ValueError('Commune name unavailable.')
    return fields[0], fields[1], fields[2]


def lookup(text: str) -> str | None:
    if len(text) > 49 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, ar = m['id'].upper(), m['verb'] == 'بلدية فرنسية'
    try:
        commune, department, region = _area(ident, int(time.monotonic() // 3600))
    except ValueError:
        return 'ما قدرت أتأكد من رمز البلدية من API Géo.' if ar else 'A matching French commune record could not be verified.'
    note = 'المصدر: API Géo. دليل إداري فقط.' if ar else 'Source: API Géo. Administrative directory only.'
    return '\n'.join([' | '.join(filter(None, (f'{commune} ({ident})', department, region))), _DOC, note])
