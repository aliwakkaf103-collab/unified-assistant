"""UK Parliament bill catalog title and originating chamber, not legal status."""
from __future__ import annotations

import re
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_API = 'https://bills-api.parliament.uk/api/v1/Bills/'
_LICENCE = 'https://www.parliament.uk/site-information/copyright-parliament/open-parliament-licence/'
_CMD = re.compile(r'^(?P<verb>uk bill|مشروع قانون بريطاني)\s*:\s*(?P<id>[1-9][0-9]{0,6})$', re.I)


@lru_cache(maxsize=128)
def _bill(ident: int) -> tuple[str, str]:
    row = public_provider_http.get(_API + str(ident), {})
    if not isinstance(row, dict) or type(row.get('billId')) is not int or row['billId'] != ident:
        raise ValueError('No exact UK Parliament bill record.')
    title, house = row.get('shortTitle'), row.get('originatingHouse')
    if not isinstance(title, str) or not (title := safe_provider_label(title, 180)):
        raise ValueError('Bill short title unavailable.')
    return title, house if house in ('Lords', 'Commons') else ''


def lookup(text: str) -> str | None:
    if len(text) > 55 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, ar = int(m['id']), m['verb'] == 'مشروع قانون بريطاني'
    try:
        title, house = _bill(ident)
    except ValueError:
        return 'ما قدرت أتأكد من سجل مشروع القانون لهاد الرقم.' if ar else 'An exact UK Parliament bill catalog record could not be verified.'
    chamber = f'\n{("المجلس عند التقديم" if ar else "Originating House")}: {house}' if house else ''
    note = 'المصدر: UK Parliament. سجل مشروع قانون، مو تأكيد إنه صار قانون.' if ar else 'Source: UK Parliament. Bill catalog metadata, not a claim that it became law.'
    return f'{title} ({ident}){chamber}\n{_API}{ident}\n{note}\nOpen Parliament Licence: {_LICENCE}'
