"""Research Organization Registry names by exact ROR ID."""
from __future__ import annotations

import re
import threading
import time

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_COMMAND = re.compile(r'^(?P<verb>ror|مؤسسة ror)\s*:\s*(?:https://ror\.org/)?(?P<id>0[0-9a-hj-km-np-tv-z]{6}[0-9]{2})$', re.I)
_LAST = float('-inf')
_LOCK = threading.Lock()


def lookup(text: str) -> str | None:
    global _LAST
    if len(text) > 70 or not (m := _COMMAND.fullmatch(text.strip())):
        return None
    ident, ar = m['id'].lower(), m['verb'].lower() == 'مؤسسة ror'
    link = 'https://ror.org/' + ident
    unavailable = 'ما قدرت أتأكد من سجل المؤسسة بـ ROR.' if ar else 'The research organization record could not be verified.'
    busy = 'جرّب بحث ROR بعد شوي.' if ar else 'Try the ROR lookup again shortly.'
    if not _LOCK.acquire(blocking=False):
        return busy
    try:
        now = time.monotonic()
        if now - _LAST < 7:
            return busy
        _LAST = now
        data = public_provider_http.get('https://api.ror.org/v2/organizations/' + ident, {})
    except ValueError:
        return unavailable
    finally:
        _LOCK.release()
    if not isinstance(data, dict) or data.get('id') != link or not isinstance(data.get('names'), list):
        return unavailable
    choices = [x for x in data['names'] if isinstance(x, dict) and isinstance(x.get('value'), str) and isinstance(x.get('types'), list) and 'ror_display' in x['types']]
    label = safe_provider_label(choices[0]['value'], 160) if choices else ''
    return f'{label}\n{link}\n' + ('المصدر: ROR' if ar else 'Source: Research Organization Registry') if label else unavailable
