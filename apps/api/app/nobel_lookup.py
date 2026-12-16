"""Nobel Prize Outreach award recipients by explicit past year and category."""
from __future__ import annotations

import re
from datetime import date
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_API = 'https://api.nobelprize.org/2.1/nobelPrizes'
_CATEGORIES = {'physics': ('phy', 'Physics'), 'chemistry': ('che', 'Chemistry'), 'literature': ('lit', 'Literature'),
               'peace': ('pea', 'Peace'), 'medicine': ('med', 'Physiology or Medicine'), 'economics': ('eco', 'Economic Sciences')}
_COMMAND = re.compile(r'^(?P<verb>nobel award|جائزة نوبل)\s*:\s*(?P<year>[0-9]{4}) (?P<category>' + '|'.join(_CATEGORIES) + r')$', re.I)


@lru_cache(maxsize=256)
def _names(year: str, code: str, category: str) -> tuple[str, ...]:
    payload = public_provider_http.get(_API, {'nobelPrizeYear': year, 'nobelPrizeCategory': code, 'limit': 2})
    rows = payload.get('nobelPrizes') if isinstance(payload, dict) else None
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(row := rows[0], dict) or row.get('awardYear') != year:
        raise ValueError('No exact Nobel award.')
    label = row.get('category')
    if not isinstance(label, dict) or label.get('en') != category:
        raise ValueError('Nobel category mismatch.')
    people = row.get('laureates')
    if not isinstance(people, list) or not 1 <= len(people) <= 3:
        raise ValueError('Nobel laureates unavailable.')
    names = []
    for person in people:
        if not isinstance(person, dict):
            raise ValueError('Nobel laureate unavailable.')
        name = person.get('knownName') or person.get('orgName')
        value = name.get('en') if isinstance(name, dict) else None
        if not isinstance(value, str) or not (value := safe_provider_label(value, 150)):
            raise ValueError('Nobel laureate name unavailable.')
        names.append(value)
    return tuple(names)


def lookup(text: str) -> str | None:
    if len(text) > 65 or not (m := _COMMAND.fullmatch(text.strip())):
        return None
    year, key, ar = m['year'], m['category'].lower(), m['verb'] == 'جائزة نوبل'
    code, category = _CATEGORIES[key]
    unavailable = 'ما قدرت أتأكد من الفائزين بهالفئة والسنة.' if ar else 'Recipients could not be verified for that exact Nobel award and year.'
    if not (1969 if key == 'economics' else 1901) <= int(year) < date.today().year:
        return unavailable
    try:
        people = _names(year, code, category)
    except ValueError:
        return unavailable
    return f'{year} | {category}: {", ".join(people)}\nhttps://www.nobelprize.org/about/developer-zone-2/\n' + (
        'المصدر: NobelPrize.org' if ar else 'Source: NobelPrize.org')
