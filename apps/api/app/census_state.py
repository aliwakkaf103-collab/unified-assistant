"""US Census TIGERweb reference: state name for an exact two-digit FIPS code."""
from __future__ import annotations

import re

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_CMD = re.compile(r'^(?P<verb>us state fips|رمز ولاية fips)\s*:\s*(?P<code>[0-9]{2})$', re.I)
_LAYER = 'https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/MapServer/0'


def lookup(text: str) -> str | None:
    if len(text) > 40 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ar, code = m['verb'].lower() == 'رمز ولاية fips', m['code']
    missing = 'ما قدرت أتأكد من رمز الولاية من التعداد الأميركي.' if ar else 'The US Census state code could not be verified.'
    try:
        data = public_provider_http.get(_LAYER + '/query', {'where':f"STATE='{code}'",'outFields':'NAME,STATE','returnGeometry':'false','f':'json'})
    except ValueError:
        return missing
    features = data.get('features') if isinstance(data, dict) else None
    if not isinstance(features, list) or len(features) != 1 or not isinstance(features[0], dict):
        return missing
    row = features[0].get('attributes')
    if not isinstance(row, dict) or row.get('STATE') != code or not isinstance(row.get('NAME'), str):
        return missing
    name = safe_provider_label(row['NAME'], 90)
    if not name:
        return missing
    return f'{name} (FIPS {code})\n{_LAYER}\n' + ('المصدر: التعداد الأميركي (TIGERweb)' if ar else 'Source: US Census Bureau TIGERweb')
