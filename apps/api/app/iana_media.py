"""Look up an exact registered text media type and RFC citations from IANA."""
from __future__ import annotations

import csv
import io
import re
import time
from functools import lru_cache

from app import public_provider_http

_URL = 'https://www.iana.org/assignments/media-types/text.csv'
_SUB = r'[a-z0-9][a-z0-9.+_-]{0,47}'
_CMD = re.compile(r'^(?P<verb>iana media type|نوع وسائط iana)\s*:\s*text/(?P<name>' + _SUB + r')$', re.I | re.ASCII)


@lru_cache(maxsize=2)
def _registry(window: int) -> dict[str, tuple[str, ...]]:
    data = public_provider_http.get(_URL, {}, text=True)
    if not isinstance(data, str) or not 1 <= len(data) <= 35_000:
        raise ValueError('No valid IANA registry.')
    entries = csv.DictReader(io.StringIO(data))
    if entries.fieldnames != ['Name', 'Template', 'Reference']:
        raise ValueError('Unexpected IANA column list.')
    rows = {}
    duplicates = set()
    for row in entries:
        name = row.get('Name')
        if not isinstance(name, str) or not re.fullmatch(_SUB, name) or row.get('Template') != f'text/{name}':
            continue
        if name in rows:
            duplicates.add(name)
        refs = row.get('Reference') or ''
        rows[name] = tuple(dict.fromkeys(re.findall(r'\[RFC ([0-9]{1,5})\]', refs)))[:8]
    return {name: refs for name, refs in rows.items() if name not in duplicates}


def lookup(text: str) -> str | None:
    if len(text) > 85 or not (m := _CMD.fullmatch(text.strip())):
        return None
    name, ar = m['name'].lower(), m['verb'].lower() == 'نوع وسائط iana'
    unavailable = 'ما قدرت أتأكد من تسجيل هاد النوع في جدول IANA للنصوص.' if ar else 'An exact text media-type registration could not be verified in IANA.'
    try:
        refs = _registry(int(time.monotonic() // 14400)).get(name)
    except (ValueError, csv.Error):
        return unavailable
    if refs is None:
        return unavailable
    label = 'مراجع RFC المسجلة' if ar else 'Listed RFC references'
    ref_text = f'\n{label}: ' + ', '.join(f'RFC {n}' for n in refs) if refs else ''
    return f'text/{name}{ref_text}\n{_URL}\nSource: IANA Media Types registry.'
