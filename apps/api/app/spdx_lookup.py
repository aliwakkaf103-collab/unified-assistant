"""Official SPDX license identifier metadata lookup, not legal advice."""
from __future__ import annotations

import re

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_CMD = re.compile(r'^(?P<verb>spdx license|رخصة spdx)\s*:\s*(?P<id>[A-Za-z0-9][A-Za-z0-9.-]{0,47})$', re.I)
_BASE = 'https://spdx.org/licenses/'


def lookup(text: str) -> str | None:
    if len(text) > 75 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ar, ident = m['verb'].lower() == 'رخصة spdx', m['id']
    unavailable = 'ما قدرت أتأكد من معرّف الرخصة في SPDX.' if ar else 'The SPDX license identifier could not be verified.'
    try:
        row = public_provider_http.get(_BASE + ident + '.json', {})
    except ValueError:
        return unavailable
    if not isinstance(row, dict) or row.get('licenseId') != ident or not isinstance(row.get('name'), str):
        return unavailable
    title = safe_provider_label(row['name'], 120)
    if not title:
        return unavailable
    note = 'المصدر: SPDX، هاد تعريف بالرخصة مو نصيحة قانونية.' if ar else 'Source: SPDX; identifier metadata, not legal advice.'
    return f'{title} ({ident})\n{_BASE}{ident}.html\n{note}'
