"""Natural Resources Canada official geographic name by exact registry key."""
from __future__ import annotations

import re
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://geogratis.gc.ca/services/geoname/en/geonames/'
_OG = 'https://open.canada.ca/en/open-government-licence-canada'
_CMD = re.compile(r'^(?P<verb>cgn name|اسم جغرافي كندي)\s*:\s*(?P<id>[A-Z]{5})$', re.I | re.ASCII)


@lru_cache(maxsize=128)
def _record(ident: str) -> tuple[str, str]:
    row = public_provider_http.get(_BASE + ident, {})
    if not isinstance(row, dict) or row.get('id') != ident or row.get('category') != 'O':
        raise ValueError('No exact currently official listing.')
    name, concise = row.get('name'), row.get('concise')
    if not isinstance(name, str) or not (name := safe_provider_label(name, 150)):
        raise ValueError('Geographic name invalid.')
    code = concise.get('code') if isinstance(concise, dict) else None
    if not isinstance(code, str) or not re.fullmatch(r'[A-Z][A-Z0-9-]{0,15}', code):
        code = ''
    return name, code


def lookup(text: str) -> str | None:
    if len(text) > 50 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, ar = m['id'].upper(), m['verb'] == 'اسم جغرافي كندي'
    try:
        title, feature = _record(ident)
    except ValueError:
        return 'ما قدرت أتأكد من اسم رسمي بهاد الرقم من الدليل الكندي.' if ar else 'A matching official Canadian geographic name could not be verified.'
    label = f'{title} | {feature}' if feature else title
    return f'{label} ({ident})\n{_BASE}{ident}\nNatural Resources Canada, Canadian Geographical Names Database.\nContains information licensed under the Open Government Licence – Canada.\n{_OG}'
