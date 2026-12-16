"""Look up the Wikidata label of an explicit QID, not a guessed name."""
from __future__ import annotations

import re

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_QUERY = re.compile(r'^(?P<verb>wikidata|ويكي بيانات)\s*:?\s*(?P<qid>Q[1-9][0-9]{0,15})$', re.I)
_BASE = 'https://www.wikidata.org/w/rest.php/wikibase/v1/entities/items/'


def lookup(text: str) -> str | None:
    if len(text) > 60 or not (m := _QUERY.fullmatch(text.strip())):
        return None
    ar = m['verb'] == 'ويكي بيانات'
    qid = m['qid'].upper()
    lang = 'ar' if ar else 'en'
    unavailable = 'ما قدرت أتأكد من اسم المعرف المطلوب بـ Wikidata.' if ar else 'I could not verify this Wikidata label.'
    try:
        value = public_provider_http.get(f'{_BASE}{qid}/labels/{lang}', {})
    except ValueError:
        return unavailable
    if not isinstance(value, str) or not value.strip():
        return unavailable
    label = safe_provider_label(value, 180)
    if not label:
        return unavailable
    return f'{label} ({qid})\nhttps://www.wikidata.org/wiki/{qid}\n' + ('المصدر: Wikidata' if ar else 'Source: Wikidata')
