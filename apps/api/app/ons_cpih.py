"""ONS UK all-items CPIH annual inflation rate for an exact historical month."""
from __future__ import annotations

import re
import time
from datetime import date
from functools import lru_cache

from app import public_provider_http

_SOURCE = 'https://www.ons.gov.uk/economy/inflationandpriceindices/timeseries/l55o/mm23'
_API = _SOURCE + '/data'
_OGL = 'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/'
_MONTHS = ('JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC')
_CMD = re.compile(r'^(?P<verb>uk cpih|تضخم cpih البريطاني)\s*:\s*(?P<day>[0-9]{4}-[0-9]{2})$', re.I | re.ASCII)


@lru_cache(maxsize=2)
def _series(window: int) -> tuple[dict, ...]:
    data = public_provider_http.get(_API, {})
    description = data.get('description') if isinstance(data, dict) else None
    if not isinstance(description, dict) or (description.get('cdid'), description.get('datasetId'), description.get('unit')) != ('L55O', 'MM23', '%'):
        raise ValueError('ONS series metadata mismatch.')
    rows = data.get('months')
    if not isinstance(rows, list) or not 1 <= len(rows) <= 1700:
        raise ValueError('ONS monthly observations unavailable.')
    return tuple(row for row in rows if isinstance(row, dict))


def _value(month: date) -> str:
    stamp = f'{month.year:04d} {_MONTHS[month.month - 1]}'
    rows = [row for row in _series(int(time.monotonic() // 21600)) if row.get('date') == stamp and row.get('sourceDataset') == 'MM23']
    value = rows[0].get('value') if len(rows) == 1 else None
    if not isinstance(value, str) or not re.fullmatch(r'-?[0-9]{1,2}\.[0-9]{1,3}', value):
        raise ValueError('No verified exact month rate.')
    return value


def lookup(text: str) -> str | None:
    if len(text) > 54 or not (m := _CMD.fullmatch(text.strip())):
        return None
    stamp, ar = m['day'], m['verb'].lower() == 'تضخم cpih البريطاني'
    unavailable = 'ما قدرت أتأكد من قراءة CPIH البريطانية لهالشهر.' if ar else 'The ONS UK CPIH annual rate could not be verified for that exact month.'
    try:
        month = date.fromisoformat(stamp + '-01')
        if not 1989 <= month.year or month >= date.today().replace(day=1):
            return unavailable
        value = _value(month)
    except ValueError:
        return unavailable
    label = 'معدل التضخم السنوي البريطاني CPIH (يشمل تكاليف سكن المالكين)' if ar else 'UK CPIH 12-month inflation rate (includes owner occupiers’ housing costs)'
    return f'{stamp} | {label}: {value}%\n{_SOURCE}\nSource: Office for National Statistics. Open Government Licence v3.0: {_OGL}'
