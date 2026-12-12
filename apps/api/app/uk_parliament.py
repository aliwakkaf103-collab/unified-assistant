"""Fetch a public UK Parliament member record by exact official ID."""
from __future__ import annotations

import re

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_QUERY = re.compile(r'^(?P<verb>uk parliament member|عضو البرلمان البريطاني)\s*:\s*(?P<id>[1-9][0-9]{0,6})$', re.I)
_BASE = 'https://members-api.parliament.uk/api/Members/'


def lookup(text: str) -> str | None:
    if len(text) > 70 or not (m := _QUERY.fullmatch(text.strip())):
        return None
    ar, ident = m['verb'] == 'عضو البرلمان البريطاني', int(m['id'])
    unavailable = 'ما قدرت أتأكد من سجل العضو الرسمي.' if ar else 'The official UK Parliament member record could not be verified.'
    try:
        data = public_provider_http.get(_BASE + str(ident), {})
    except ValueError:
        return unavailable
    row = data.get('value') if isinstance(data, dict) else None
    if not isinstance(row, dict) or type(row.get('id')) is not int or row['id'] != ident or not isinstance(row.get('nameDisplayAs'), str):
        return unavailable
    name = safe_provider_label(row['nameDisplayAs'], 140)
    if not name:
        return unavailable
    return f'{name}\n{_BASE}{ident}\n' + ('المصدر: سجل البرلمان البريطاني. ما بيأكد المنصب الحالي.' if ar else 'Source: UK Parliament member record; not a claim about current office.')
