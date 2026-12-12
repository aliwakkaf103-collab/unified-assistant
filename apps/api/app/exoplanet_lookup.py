"""Discovery metadata from fixed NASA Exoplanet Archive queries."""
from __future__ import annotations

import re
from datetime import date
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://exoplanetarchive.ipac.caltech.edu/TAP/sync'
_DOC = 'https://exoplanetarchive.ipac.caltech.edu/docs/TAP/usingTAP.html'
_PLANETS = {'trappist-1 e': 'TRAPPIST-1 e', 'kepler-22 b': 'Kepler-22 b', '51 peg b': '51 Peg b'}
_QUERIES = {name: f"select top 2 pl_name,hostname,discoverymethod,disc_year from pscomppars where pl_name='{name}'"
            for name in _PLANETS.values()}
_CMD = re.compile(r'^(?P<verb>exoplanet|كوكب خارجي)\s*:\s*(?P<planet>trappist-1 e|kepler-22 b|51 peg b)$', re.I)


@lru_cache(maxsize=3)
def _record(name: str) -> tuple[str, str, int]:
    payload = public_provider_http.get(_BASE, {'query': _QUERIES[name], 'format': 'json'})
    if not isinstance(payload, list) or len(payload) != 1 or not isinstance(row := payload[0], dict) or row.get('pl_name') != name:
        raise ValueError('No exact NASA Exoplanet Archive record.')
    year = row.get('disc_year')
    if type(year) is not int or not 1850 <= year <= date.today().year:
        raise ValueError('Discovery year unavailable.')
    fields = tuple(safe_provider_label(v, 90) if isinstance(v := row.get(k), str) else '' for k in ('hostname', 'discoverymethod'))
    if not all(fields):
        raise ValueError('Discovery fields unavailable.')
    return fields[0], fields[1], year


def lookup(text: str) -> str | None:
    if len(text) > 55 or not (m := _CMD.fullmatch(text.strip())):
        return None
    name, ar = _PLANETS[m['planet'].lower()], m['verb'] == 'كوكب خارجي'
    try:
        host, method, year = _record(name)
    except ValueError:
        return 'ما قدرت أتأكد من سجل اكتشاف هالكوكب من ناسا.' if ar else 'The NASA Exoplanet Archive record could not be verified.'
    summary = f'النجم المضيف: {host} | طريقة الاكتشاف: {method} | {year}' if ar else f'Host: {host} | Discovery method: {method} | {year}'
    source = 'المصدر: أرشيف ناسا للكواكب الخارجية' if ar else 'Source: NASA Exoplanet Archive'
    return f'{name}\n{summary}\n{_DOC}\n{source}'
