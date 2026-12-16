"""Historical country-level Syrian refugee figures reported by UNHCR."""
from __future__ import annotations

import re
import time
from datetime import date
from functools import lru_cache

from app import public_provider_http

_API = 'https://api.unhcr.org/population/v1/population/'
_SOURCE = 'https://www.unhcr.org/refugee-statistics/'
_TERMS = 'https://www.unhcr.org/what-we-do/data-and-publications/data-and-statistics/terms-use-datasets'
_HOSTS = {'JOR': ('Jordan', 'الأردن'), 'LBN': ('Lebanon', 'لبنان'), 'TUR': ('Türkiye', 'تركيا')}
_CMD = re.compile(r'^(?P<verb>unhcr syrian refugees|لاجئون سوريون unhcr)\s*:\s*(?P<host>JOR|LBN|TUR) (?P<year>20[0-9]{2})$', re.I | re.ASCII)


@lru_cache(maxsize=64)
def _refugees(host: str, year: int, window: int) -> int:
    params = {'yearFrom': year, 'yearTo': year, 'coo': 'SYR', 'coa': host, 'cf_type': 'ISO', 'limit': 2}
    data = public_provider_http.get(_API, params)
    if not isinstance(data, dict) or (data.get('page'), data.get('maxPages')) != (1, 1):
        raise ValueError('No unambiguous UNHCR population page.')
    rows = data.get('items')
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(row := rows[0], dict):
        raise ValueError('No exact UNHCR population row.')
    if (row.get('year'), row.get('coo_iso'), row.get('coa_iso')) != (year, 'SYR', host):
        raise ValueError('UNHCR country or year mismatch.')
    count = row.get('refugees')
    if type(count) is not int or not 1000 <= count <= 20_000_000:
        raise ValueError('UNHCR figure unavailable within the supported reporting scope.')
    return count


def lookup(text: str) -> str | None:
    if len(text) > 65 or not (m := _CMD.fullmatch(text.strip())):
        return None
    host, year, ar = m['host'].upper(), int(m['year']), m['verb'].lower() == 'لاجئون سوريون unhcr'
    unavailable = 'ما قدرت أتأكد من رقم مطابق لهالبلد والسنة من UNHCR.' if ar else 'A UNHCR figure could not be verified for that exact country and year.'
    if not 2012 <= year < date.today().year:
        return unavailable
    try:
        value = _refugees(host, year, int(time.monotonic() // 21600))
    except ValueError:
        return unavailable
    country = _HOSTS[host][int(ar)]
    desc = (f'لاجئون من سوريا في {country}، نهاية {year}: {value:,}' if ar else
            f'Refugees from Syria in {country}, end of {year}: {value:,}')
    note = ('رقم تاريخي من الفئة المسجلة، مو عدد كل النازحين أو رقم حالي.' if ar else
            'Historical figure for the reported refugee category, not all displaced people or a current count.')
    return f'{desc}\n{note}\nSource: UNHCR Refugee Population Statistics Database.\n{_SOURCE}\n{_TERMS}'
