"""npm's reported download count for an explicit past date range."""
from __future__ import annotations

import re
from datetime import date

from app import public_provider_http

_CMD = re.compile(r'^(?P<verb>npm downloads|تنزيلات npm)\s*:\s*(?P<pkg>react|vite|vitest) (?P<start>[0-9]{4}-[0-9]{2}-[0-9]{2}) (?P<end>[0-9]{4}-[0-9]{2}-[0-9]{2})$',re.I)
_BASE='https://api.npmjs.org/downloads/point/'


def lookup(text: str) -> str | None:
    if len(text)>75 or not (m := _CMD.fullmatch(text.strip())):
        return None
    pkg, a, b, ar = m['pkg'].lower(),m['start'],m['end'],m['verb'].lower()=='تنزيلات npm'
    unavailable='ما قدرت أتأكد من عدّاد تنزيلات npm لهالفترة.' if ar else 'The npm download count could not be verified for that interval.'
    try:
        start,end=date.fromisoformat(a),date.fromisoformat(b)
        if not start<=end<date.today() or (end-start).days>30:
            return unavailable
        url=f'{_BASE}{a}:{b}/{pkg}'
        data=public_provider_http.get(url,{})
    except ValueError:
        return unavailable
    if not isinstance(data,dict) or (data.get('package'),data.get('start'),data.get('end'))!=(pkg,a,b) or type(data.get('downloads')) is not int or data['downloads']<0:
        return unavailable
    note='المصدر: npm. تنزيلات مسجّلة، مو عدد مستخدمين أو تقييم جودة.' if ar else 'Source: npm. Recorded downloads, not unique users or a quality rating.'
    return f'{pkg} | {a} → {b} | {data["downloads"]:,}\n{url}\n{note}'
