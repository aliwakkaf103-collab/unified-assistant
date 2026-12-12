"""Explicit global recent-earthquake catalog lookup, never an alert or prediction."""
from __future__ import annotations

import math
import re
from datetime import datetime, timezone

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_FEED = 'https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_hour.geojson'
_AR = 'زلازل الساعة الأخيرة'
_COMMANDS = {_AR, 'usgs past hour', 'usgs earthquakes past hour'}


def lookup(text: str) -> str | None:
    text = text.strip().lower()
    if text not in _COMMANDS:
        return None
    ar = text == _AR
    unavailable = 'ما قدرت أتأكد من سجل USGS للساعة الأخيرة.' if ar else 'The USGS past-hour catalog could not be verified.'
    try:
        data = public_provider_http.get(_FEED, {})
    except ValueError:
        return unavailable
    if not isinstance(data, dict) or data.get('type') != 'FeatureCollection':
        return unavailable
    meta, events = data.get('metadata'), data.get('features')
    generated = meta.get('generated') if isinstance(meta, dict) else None
    now = int(datetime.now(timezone.utc).timestamp() * 1000)
    if type(generated) is not int or not now - 600_000 <= generated <= now + 60_000 or not isinstance(events, list):
        return unavailable
    rows = []
    for event in events:
        prop = event.get('properties') if isinstance(event, dict) else None
        if not isinstance(prop, dict) or prop.get('type') != 'earthquake':
            continue
        stamp, mag, place = prop.get('time'), prop.get('mag'), prop.get('place')
        eid = event.get('id')
        if (type(stamp) is not int or not now - 3_600_000 <= stamp <= now or type(mag) not in (int, float) or not -5 <= mag <= 12 or not math.isfinite(mag)
                or not isinstance(place, str) or not isinstance(eid, str) or not re.fullmatch(r'[a-z0-9]{4,40}', eid, re.I)):
            continue
        place = safe_provider_label(place, 100)
        rows.append((stamp, f'M{mag:g} | {place} | https://earthquake.usgs.gov/earthquakes/eventpage/{eid}'))
    header = 'سجل USGS العالمي، آخر ساعة. هاد مو إنذار أو تنبؤ.' if ar else 'USGS global catalog, past hour. This is not an alert or prediction.'
    if not rows:
        return header + '\n' + ('ما في أحداث قابلة للعرض بهالنتيجة.' if ar else 'No displayable events in this response.') + '\n' + _FEED
    lines = [datetime.fromtimestamp(t / 1000, timezone.utc).strftime('%H:%M UTC') + ' | ' + line for t, line in sorted(rows, reverse=True)[:3]]
    return '\n'.join([header, *lines])
