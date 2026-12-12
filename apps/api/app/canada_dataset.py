"""Government of Canada Open Government catalog record by exact public UUID."""
from __future__ import annotations

import re
import time
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_API = 'https://open.canada.ca/data/en/api/3/action/package_show'
_SOURCE = 'https://open.canada.ca/data/en/dataset/'
_OG = 'https://open.canada.ca/en/open-government-licence-canada'
_UUID = r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}'
_CMD = re.compile(r'^(?P<verb>canada dataset|بيانات كندية)\s*:\s*(?P<id>' + _UUID + r')$', re.I | re.ASCII)


@lru_cache(maxsize=128)
def _record(ident: str, window: int) -> tuple[str, str]:
    response = public_provider_http.get(_API, {'id': ident})
    if not isinstance(response, dict) or response.get('success') is not True:
        raise ValueError('No successful Open Government catalog response.')
    row = response.get('result')
    if (not isinstance(row, dict) or row.get('id') != ident or row.get('private') is not False or
            row.get('state') != 'active' or row.get('license_id') != 'ca-ogl-lgo'):
        raise ValueError('No exact public OGL-Canada result.')
    org = row.get('organization')
    values = row.get('title'), org.get('title') if isinstance(org, dict) else None
    title, publisher = (safe_provider_label(value, 160) if isinstance(value, str) else '' for value in values)
    if not title or not publisher:
        raise ValueError('Missing catalog fields.')
    return title, publisher


def lookup(text: str) -> str | None:
    if len(text) > 72 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, ar = m['id'].lower(), m['verb'] == 'بيانات كندية'
    try:
        title, publisher = _record(ident, int(time.monotonic() // 1800))
    except ValueError:
        return 'ما قدرت أتأكد من سجل بيانات كندي عام لهالرقم.' if ar else 'An exact public Government of Canada dataset catalog record could not be verified.'
    note = 'المصدر: بوابة الحكومة المفتوحة الكندية. سجل الفهرس فقط.' if ar else 'Source: Government of Canada Open Government portal. Catalog metadata only.'
    return f'{title}\n{publisher}\n{_SOURCE}{ident}\n{note}\nContains information licensed under the Open Government Licence – Canada.\n{_OG}'
