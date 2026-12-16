"""ABS dataflow catalog metadata, not observations or predictions."""
from __future__ import annotations

import re
import time
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://data.api.abs.gov.au/rest/dataflow/ABS/'
_DOC = 'https://www.abs.gov.au/statistics/application-programming-interfaces-apis/data-api-user-guide'
_TERMS = 'https://www.abs.gov.au/website-privacy-copyright-and-disclaimer'
_CMD = re.compile(r'^(?P<verb>abs dataflow|جدول إحصاء أسترالي)\s*:\s*(?P<code>[A-Z][A-Z0-9_]{1,24})$', re.I | re.ASCII)


@lru_cache(maxsize=128)
def _meta(code: str, window: int) -> tuple[str, str]:
    result = public_provider_http.get(f'{_BASE}{code}/latest', {'references': 'none', 'detail': 'allcompletestubs'})
    obj = result.get('data') if isinstance(result, dict) else None
    flows = obj.get('dataflows') if isinstance(obj, dict) else None
    if not isinstance(flows, list) or len(flows) != 1 or not isinstance(row := flows[0], dict):
        raise ValueError('ABS dataflow not unique.')
    if (row.get('id'), row.get('agencyID')) != (code, 'ABS'):
        raise ValueError('Not the exact ABS dataflow.')
    ver, title = row.get('version'), row.get('name')
    if not isinstance(ver, str) or not re.fullmatch(r'[0-9]{1,4}(?:[.][0-9]{1,4}){1,3}', ver):
        raise ValueError('ABS version unavailable.')
    if not isinstance(title, str) or not (title := safe_provider_label(title, 150)):
        raise ValueError('ABS title unavailable.')
    return title, ver


def lookup(text: str) -> str | None:
    if len(text) > 63 or not (m := _CMD.fullmatch(text.strip())):
        return None
    code, ar = m['code'].upper(), m['verb'] == 'جدول إحصاء أسترالي'
    try:
        name, version = _meta(code, int(time.monotonic() // 3600))
    except ValueError:
        return 'ما قدرت أتأكد من سجل إحصائي مطابق من أستراليا.' if ar else 'A matching Australian Bureau of Statistics dataflow could not be verified.'
    return f'{name} ({code}) | catalog version {version}\n{_DOC}\nSource: Australian Bureau of Statistics. Catalog metadata only.\n{_TERMS}'
