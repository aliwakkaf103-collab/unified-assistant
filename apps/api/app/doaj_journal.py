"""DOAJ journal-level metadata by validated electronic ISSN only."""
from __future__ import annotations

import re
import time
from functools import lru_cache
from urllib.parse import quote

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://doaj.org/api/search/journals/'
_DOC = 'https://doaj.org/api/docs'
_CMD = re.compile(r'^(?P<verb>doaj journal|دورية doaj)\s*:\s*(?P<issn>[0-9]{4}-[0-9]{3}[0-9X])$', re.I | re.ASCII)


def _valid(issn: str) -> bool:
    digits = issn.replace('-', '')
    return sum((10 if n == 'X' else int(n)) * (8 - k) for k,n in enumerate(digits)) % 11 == 0


@lru_cache(maxsize=128)
def _journal(issn: str, window: int) -> tuple[str, str]:
    path = quote(f'bibjson.eissn:"{issn}"', safe='')
    payload = public_provider_http.get(_BASE + path, {'pageSize': 2})
    if not isinstance(payload, dict) or type(payload.get('total')) is not int or payload['total'] != 1:
        raise ValueError('No unique DOAJ journal record.')
    entries = payload.get('results')
    item = entries[0].get('bibjson') if isinstance(entries, list) and len(entries) == 1 and isinstance(entries[0], dict) else None
    if not isinstance(item, dict) or item.get('eissn') != issn:
        raise ValueError('DOAJ electronic ISSN mismatch.')
    publisher = item.get('publisher')
    raw = item.get('title'), publisher.get('name') if isinstance(publisher, dict) else None
    title, name = (safe_provider_label(v, 150) if isinstance(v, str) else '' for v in raw)
    if not title:
        raise ValueError('DOAJ title missing.')
    return title, name


def lookup(text: str) -> str | None:
    if len(text) > 48 or not (m := _CMD.fullmatch(text.strip())):
        return None
    issn, ar = m['issn'].upper(), m['verb'].lower() == 'دورية doaj'
    unavailable = 'ما قدرت أتأكد من سجل دورية مطابق لهالرقم الإلكتروني.' if ar else 'A matching DOAJ journal entry could not be verified for that electronic ISSN.'
    try:
        if not _valid(issn):
            return unavailable
        title, publisher = _journal(issn, int(time.monotonic() // 3600))
    except ValueError:
        return unavailable
    return '\n'.join([f'{title} (eISSN {issn})', *([publisher] if publisher else []), _DOC, 'Source: DOAJ journal metadata (CC0). No journal quality assessment.'])
