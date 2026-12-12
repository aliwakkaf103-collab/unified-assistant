"""NOAA CO-OPS tide station directory, without measurements or predictions."""
from __future__ import annotations

import re
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://api.tidesandcurrents.noaa.gov/mdapi/prod/webapi/stations/'
_CMD = re.compile(r'^(?P<verb>noaa tide station|محطة مد وجزر noaa)\s*:\s*(?P<id>[0-9]{7})$', re.I)


@lru_cache(maxsize=128)
def _station(ident: str) -> tuple[str, str]:
    payload = public_provider_http.get(f'{_BASE}{ident}.json', {})
    rows = payload.get('stations') if isinstance(payload, dict) else None
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(row := rows[0], dict):
        raise ValueError('NOAA station unavailable.')
    if row.get('id') != ident or row.get('tidal') is not True:
        raise ValueError('No exact tidal station.')
    name, state = row.get('name'), row.get('state')
    if not isinstance(name, str) or not (name := safe_provider_label(name, 110)):
        raise ValueError('Station name invalid.')
    if not isinstance(state, str) or not re.fullmatch(r'[A-Z]{2}', state):
        state = ''
    return name, state


def lookup(text: str) -> str | None:
    if len(text) > 55 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, ar = m['id'], m['verb'].lower() == 'محطة مد وجزر noaa'
    try:
        name, state = _station(ident)
    except ValueError:
        return 'ما قدرت أتأكد من سجل محطة المد والجزر.' if ar else 'No exact NOAA tidal station directory record could be verified.'
    location = f'{name}, {state}' if state else name
    note = 'المصدر: NOAA CO-OPS. سجل المحطة، مو منسوب أو توقع.' if ar else 'Source: NOAA CO-OPS. Station record, not a water level or prediction.'
    return f'{location} ({ident})\n{_BASE}{ident}.json\n{note}'
