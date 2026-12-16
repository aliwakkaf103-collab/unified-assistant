"""RubyGems public release date by exact known package and version."""
from __future__ import annotations

import re
from datetime import date
from functools import lru_cache

from app import public_provider_http

_API = 'https://rubygems.org/api/v2/rubygems/'
_CMD = re.compile(r'^(?P<verb>gem version|نسخة rubygems)\s*:\s*(?P<gem>rails|rake|bundler) (?P<version>[0-9]{1,4}(?:[.][0-9]{1,4}){2,3})$', re.I | re.ASCII)


@lru_cache(maxsize=128)
def _created(gem: str, version: str) -> str:
    item = public_provider_http.get(f'{_API}{gem}/versions/{version}.json', {})
    if not isinstance(item, dict) or (item.get('name'), item.get('version'), item.get('platform')) != (gem, version, 'ruby'):
        raise ValueError('No verified exact RubyGems release.')
    stamp = item.get('version_created_at')
    if not isinstance(stamp, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[.][0-9]{1,9})?Z', stamp):
        raise ValueError('RubyGems time invalid.')
    day = date.fromisoformat(stamp[:10])
    if day > date.today():
        raise ValueError('Future release record not verified.')
    return day.isoformat()


def lookup(text: str) -> str | None:
    if len(text) > 60 or not (m := _CMD.fullmatch(text.strip())):
        return None
    gem, version, ar = m['gem'].lower(), m['version'], m['verb'].lower() == 'نسخة rubygems'
    try:
        day = _created(gem, version)
    except ValueError:
        return 'ما قدرت أتأكد من سجل هالنسخة على RubyGems.' if ar else 'An exact RubyGems release record could not be verified.'
    label = 'تاريخ النشر في السجل' if ar else 'Registry release date'
    return f'{gem} {version} | {label}: {day} UTC\n{_API}{gem}/versions/{version}.json\nSource: RubyGems.org. Release metadata only, not a security assessment.'
