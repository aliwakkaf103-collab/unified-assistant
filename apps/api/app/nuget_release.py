"""NuGet.org registration metadata for an exact listed release, no packages."""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from functools import lru_cache

from app import public_provider_http

_BASE = 'https://api.nuget.org/v3/registration5-gz-semver2/'
_DOC = 'https://learn.microsoft.com/en-us/nuget/api/registration-base-url-resource'
_CMD = re.compile(r'^(?P<verb>nuget release|إصدار nuget)\s*:\s*(?P<name>newtonsoft[.]json|nunit|serilog) (?P<v>[0-9]{1,4}(?:[.][0-9]{1,4}){2})$', re.I | re.ASCII)


@lru_cache(maxsize=128)
def _release(package: str, version: str, window: int) -> str:
    received_url = f'{_BASE}{package}/{version}.json'
    data = public_provider_http.get(received_url, {})
    if not isinstance(data, dict) or data.get('@id') != received_url or data.get('listed') is not True:
        raise ValueError('No exact listed NuGet package version.')
    stamp = data.get('published')
    if not isinstance(stamp, str) or not 20 <= len(stamp) <= 40:
        raise ValueError('NuGet publication time unavailable.')
    parsed = datetime.fromisoformat(stamp.removesuffix('Z') + ('+00:00' if stamp.endswith('Z') else ''))
    if parsed.tzinfo is None or not 2000 <= parsed.year or parsed > datetime.now(timezone.utc):
        raise ValueError('No valid NuGet publication date.')
    return parsed.astimezone(timezone.utc).date().isoformat()


def lookup(text: str) -> str | None:
    if len(text) > 65 or not (m := _CMD.fullmatch(text.strip())):
        return None
    pkg, version, ar = m['name'].lower(), m['v'], m['verb'].lower() == 'إصدار nuget'
    try:
        day = _release(pkg, version, int(time.monotonic() // 3600))
    except ValueError:
        return 'ما قدرت أتأكد من سجل نسخة مدرجة على NuGet.org.' if ar else 'An exact listed NuGet.org release could not be verified.'
    label = 'تاريخ النشر في السجل' if ar else 'Registry publication date'
    return f'{pkg} {version} | {label}: {day} UTC\n{_BASE}{pkg}/{version}.json\n{_DOC}\nSource: NuGet.org. Registration metadata only, not package safety.'
