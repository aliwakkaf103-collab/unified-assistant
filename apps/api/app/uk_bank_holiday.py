"""Positive exact-date listing from the GOV.UK bank holiday calendar."""
from __future__ import annotations

import re
import time
from datetime import date
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_API = 'https://www.gov.uk/bank-holidays.json'
_SOURCE = 'https://www.gov.uk/bank-holidays'
_OGL = 'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/'
_REGIONS = {'england-and-wales': 'England and Wales', 'scotland': 'Scotland', 'northern-ireland': 'Northern Ireland'}
_CMD = re.compile(r'^(?P<verb>uk bank holiday|عطلة مصرفية بريطانية)\s*:\s*(?P<region>england-and-wales|scotland|northern-ireland) (?P<day>[0-9]{4}-[0-9]{2}-[0-9]{2})$', re.I)


@lru_cache(maxsize=2)
def _calendar(window: int) -> dict:
    payload = public_provider_http.get(_API, {})
    if not isinstance(payload, dict):
        raise ValueError('GOV.UK calendar unavailable.')
    return payload


def _entry(region: str, day: str) -> tuple[str, str]:
    segment = _calendar(int(time.monotonic() // 1800)).get(region)
    events = segment.get('events') if isinstance(segment, dict) and segment.get('division') == region else None
    if not isinstance(events, list) or not 1 <= len(events) <= 400:
        raise ValueError('GOV.UK region unavailable.')
    hits = [event for event in events if isinstance(event, dict) and event.get('date') == day]
    if len(hits) != 1:
        raise ValueError('No exact, unambiguous holiday entry.')
    title, notes = hits[0].get('title'), hits[0].get('notes')
    if not isinstance(title, str) or not (title := safe_provider_label(title, 110)):
        raise ValueError('Holiday title unavailable.')
    return title, safe_provider_label(notes, 110) if isinstance(notes, str) else ''


def lookup(text: str) -> str | None:
    if len(text) > 82 or not (m := _CMD.fullmatch(text.strip())):
        return None
    day, region, ar = m['day'], m['region'].lower(), m['verb'] == 'عطلة مصرفية بريطانية'
    try:
        date.fromisoformat(day)
        title, notes = _entry(region, day)
    except ValueError:
        return 'ما قدرت أتأكد من وجود عطلة مُدرجة لهالمنطقة والتاريخ على GOV.UK.' if ar else 'A GOV.UK bank holiday listing could not be verified for that region and date.'
    name = title + (f' ({notes})' if notes else '')
    return f'{day} | {_REGIONS[region]}: {name}\n{_SOURCE}\nContains public sector information licensed under the Open Government Licence v3.0.\n{_OGL}'
