"""Read-only NASA catalog links for explicitly selected public topics."""
from __future__ import annotations

import re
from urllib.parse import quote

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_TOPICS = {"apollo 11": "Apollo 11", "أبولو 11": "Apollo 11", "mars": "Mars", "المريخ": "Mars", "saturn": "Saturn", "زحل": "Saturn"}
_COMMAND = re.compile(r"^(?P<verb>nasa images|صور ناسا)\s*:\s*(?P<topic>[\w ]{2,20})$", re.I)
_URL = "https://images-api.nasa.gov/search"


def lookup(text: str) -> str | None:
    if len(text) > 60 or not (m := _COMMAND.fullmatch(text.strip())):
        return None
    ar = m['verb'] == 'صور ناسا'
    topic = _TOPICS.get(m['topic'].lower())
    if not topic:
        return 'اختار أبولو 11، المريخ أو زحل.' if ar else 'Choose Apollo 11, Mars, or Saturn.'
    unavailable = 'ما قدرت أتأكد من نتائج مكتبة ناسا.' if ar else 'NASA Image Library results could not be verified.'
    try:
        data = public_provider_http.get(_URL, {'q': topic, 'media_type': 'image', 'page_size': 3})
    except ValueError:
        return unavailable
    coll = data.get('collection') if isinstance(data, dict) else None
    items = coll.get('items') if isinstance(coll, dict) else None
    if not isinstance(items, list):
        return unavailable
    rows = []
    for item in items[:3]:
        fields = item.get('data') if isinstance(item, dict) else None
        f = fields[0] if isinstance(fields, list) and fields and isinstance(fields[0], dict) else {}
        nid, title = f.get('nasa_id'), f.get('title')
        if (f.get('media_type') != 'image' or not isinstance(nid, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', nid)
                or not isinstance(title, str)):
            continue
        title = safe_provider_label(title, 160)
        if title:
            rows.append(f'{title}\nhttps://images.nasa.gov/details/{quote(nid, safe="")}')
    return '\n'.join(['مكتبة صور ناسا:' if ar else 'NASA Image Library:', *rows]) if rows else unavailable
