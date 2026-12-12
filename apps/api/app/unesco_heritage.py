"""UNESCO DataHub intangible heritage title, inscription year and list type."""
from __future__ import annotations

import re
import time
from datetime import date
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_API = 'https://data.unesco.org/api/explore/v2.1/catalog/datasets/ich001/records'
_SOURCE = 'https://data.unesco.org/explore/assets/ich001/'
_LICENCE = 'https://creativecommons.org/licenses/by-sa/4.0/'
_CMD = re.compile(r'^(?P<verb>unesco heritage entry|تراث يونسكو)\s*:\s*(?P<id>[0-9]{1,6}) (?P<lang>en|fr)$', re.I | re.ASCII)
_LISTS = {'RL': ('Representative List', 'القائمة التمثيلية'),
          'USL': ('Urgent Safeguarding List', 'قائمة الصون العاجل'),
          'GSP': ('Register of Good Safeguarding Practices', 'سجل ممارسات الصون الجيدة')}


@lru_cache(maxsize=128)
def _record(ident: int, window: int) -> tuple[str, str, str, str]:
    payload = public_provider_http.get(_API, {
        'where': f'ich_public_ref={ident}', 'limit': 2,
        'select': 'ich_public_ref,title_en,title_fr,inscription_year,type_acronym',
    })
    if not isinstance(payload, dict) or type(payload.get('total_count')) is not int or payload['total_count'] != 1:
        raise ValueError('No unique heritage entry.')
    rows = payload.get('results')
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(row := rows[0], dict) or row.get('ich_public_ref') != str(ident):
        raise ValueError('Heritage entry ID mismatch.')
    year, category = row.get('inscription_year'), row.get('type_acronym')
    if (not isinstance(year, str) or not re.fullmatch(r'[0-9]{4}', year) or not 2000 <= int(year) <= date.today().year or
            not isinstance(category, str) or category not in _LISTS):
        raise ValueError('Heritage listing metadata unavailable.')
    names = tuple(safe_provider_label(v, 165) if isinstance(v := row.get(key), str) else '' for key in ('title_en', 'title_fr'))
    return names[0], names[1], year, category


def lookup(text: str) -> str | None:
    if len(text) > 65 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, french, ar = int(m['id']), m['lang'].lower() == 'fr', m['verb'] == 'تراث يونسكو'
    unavailable = 'ما قدرت أتأكد من سجل التراث بهالرقم واللغة.' if ar else 'A matching UNESCO intangible heritage entry could not be verified in that language.'
    try:
        en, fr, year, category = _record(ident, int(time.monotonic() // 3600))
        title = fr if french else en
        if not title:
            return unavailable
    except ValueError:
        return unavailable
    return f'{title} (ref. {ident:05d})\n{year} | {_LISTS[category][int(ar)]}\n{_SOURCE}\nSource: UNESCO DataHub, CC BY-SA 4.0. Catalog fields only: {_LICENCE}'
