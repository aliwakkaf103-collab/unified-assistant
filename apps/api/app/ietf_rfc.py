"""IETF Datatracker bibliographic metadata by exact RFC number."""
from __future__ import annotations

import re
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://datatracker.ietf.org/doc/'
_CMD = re.compile(r'^(?P<verb>ietf rfc|وثيقة ietf)\s*:\s*(?P<rfc>[1-9][0-9]{0,4})$', re.I)


@lru_cache(maxsize=128)
def _metadata(rfc: str) -> tuple[str, str]:
    row = public_provider_http.get(f'{_BASE}rfc{rfc}/doc.json', {})
    if not isinstance(row, dict) or row.get('name') != f'rfc{rfc}':
        raise ValueError('No matching RFC metadata.')
    title, level = row.get('title'), row.get('std_level')
    if not isinstance(title, str) or not (title := safe_provider_label(title, 180)):
        raise ValueError('RFC title unavailable.')
    return title, safe_provider_label(level, 70) if isinstance(level, str) else ''


def lookup(text: str) -> str | None:
    if len(text) > 42 or not (m := _CMD.fullmatch(text.strip())):
        return None
    rfc, ar = m['rfc'], m['verb'].lower() == 'وثيقة ietf'
    try:
        title, level = _metadata(rfc)
    except ValueError:
        return 'ما قدرت أتأكد من سجل هالوثيقة من IETF.' if ar else 'IETF Datatracker did not provide a verified record for that RFC number.'
    source = 'المصدر: IETF Datatracker. معلومات الفهرس فقط.' if ar else 'Source: IETF Datatracker. Catalog metadata only.'
    return '\n'.join([f'RFC {rfc}: {title}', *([level] if level else []), f'{_BASE}rfc{rfc}/doc.json', source])
