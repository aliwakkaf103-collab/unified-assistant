"""FederalRegister.gov publication metadata, not legal reliance or advice."""
from __future__ import annotations

import re
from datetime import date
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://www.federalregister.gov/api/v1/documents/'
_FIELDS = ('document_number', 'title', 'type', 'publication_date')
_CMD = re.compile(r'^(?P<verb>us register|السجل الفدرالي الأمريكي)\s*:\s*(?P<id>[0-9]{4}-[0-9]{5})$', re.I)
_TYPES = {'Notice', 'Proposed Rule', 'Rule', 'Presidential Document'}


@lru_cache(maxsize=128)
def _entry(ident: str) -> tuple[str, str, str]:
    info = public_provider_http.get(f'{_BASE}{ident}.json', {'fields[]': _FIELDS})
    if not isinstance(info, dict) or info.get('document_number') != ident:
        raise ValueError('No exact Federal Register record.')
    stamp, title, kind = info.get('publication_date'), info.get('title'), info.get('type')
    if not isinstance(stamp, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', stamp) or date.fromisoformat(stamp) > date.today():
        raise ValueError('Publication date unavailable.')
    if not isinstance(title, str) or not (title := safe_provider_label(title, 210)) or not isinstance(kind, str) or kind not in _TYPES:
        raise ValueError('Metadata unavailable.')
    return title, kind, stamp


def lookup(text: str) -> str | None:
    if len(text) > 60 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, ar = m['id'], m['verb'] == 'السجل الفدرالي الأمريكي'
    try:
        title, kind, published = _entry(ident)
    except ValueError:
        return 'ما قدرت أتأكد من سجل نشر مطابق لهالرقم.' if ar else 'No matching Federal Register publication record could be verified.'
    note = 'المصدر: FederalRegister.gov. سجل النشر، مو نص قانوني معتمد أو تأكيد إنه ساري.' if ar else 'Source: FederalRegister.gov. Publication metadata, not official legal text or current legal effect.'
    return f'{ident} | {kind} | {published}\n{title}\n{_BASE}{ident}.json\n{note}'
