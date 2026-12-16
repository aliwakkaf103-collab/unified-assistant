"""US National Weather Service station catalog; no forecasts or alerts."""
from __future__ import annotations

import re

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_COMMAND = re.compile(r'^(?P<verb>nws station|محطة طقس أميركية)\s*:\s*(?P<id>[A-Z0-9]{3,8})$', re.I)
_BASE = 'https://api.weather.gov/stations/'


def lookup(text: str) -> str | None:
    if len(text) > 60 or not (m := _COMMAND.fullmatch(text.strip())):
        return None
    ar, ident = m['verb'] == 'محطة طقس أميركية', m['id'].upper()
    failure = 'ما قدرت أتأكد من سجل المحطة بخدمة الطقس الأميركية.' if ar else 'The NWS station record could not be verified.'
    try:
        data = public_provider_http.get(_BASE + ident, {})
    except ValueError:
        return failure
    row = data.get('properties') if isinstance(data, dict) else None
    if not isinstance(row, dict) or row.get('stationIdentifier') != ident or not isinstance(row.get('name'), str):
        return failure
    name = safe_provider_label(row['name'], 150)
    if not name:
        return failure
    source = 'المصدر: خدمة الطقس الأميركية، سجل المحطة فقط.' if ar else 'Source: US National Weather Service, station metadata only.'
    return f'{name} ({ident})\n{_BASE}{ident}\n{source}'
