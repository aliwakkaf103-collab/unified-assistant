"""MBTA station directory details from MassDOT, not trip or service status."""
from __future__ import annotations

import re
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://api-v3.mbta.com/stops/'
_ID = r'place-[a-z0-9]{2,14}'
_COMMAND = re.compile(r'^(?P<verb>mbta station|محطة mbta)\s*:\s*(?P<id>' + _ID + r')$', re.I)
_FIELDS = 'name,municipality,location_type'


@lru_cache(maxsize=128)
def _station(ident: str) -> tuple[str, str]:
    payload = public_provider_http.get(_BASE + ident, {'fields[stop]': _FIELDS})
    row = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(row, dict) or row.get('id') != ident or row.get('type') != 'stop':
        raise ValueError('MBTA station record mismatch.')
    fields = row.get('attributes')
    if not isinstance(fields, dict) or type(fields.get('location_type')) is not int or fields['location_type'] != 1:
        raise ValueError('No matching station.')
    name, city = (safe_provider_label(v, 120) if isinstance(v := fields.get(k), str) else '' for k in ('name', 'municipality'))
    if not name or not city:
        raise ValueError('Station directory incomplete.')
    return name, city


def lookup(text: str) -> str | None:
    if len(text) > 58 or not (m := _COMMAND.fullmatch(text.strip())):
        return None
    ident, ar = m['id'].lower(), m['verb'].lower() == 'محطة mbta'
    try:
        name, city = _station(ident)
    except ValueError:
        return 'ما قدرت أتأكد من سجل هالمحطة.' if ar else 'A matching MBTA station directory record could not be verified.'
    source = 'المصدر: MassDOT، دليل محطات MBTA فقط. مو حالة الخدمة.' if ar else 'Data provider: MassDOT. MBTA station directory only, not service status.'
    return f'{name} | {city} ({ident})\n{_BASE}{ident}\n{source}'
