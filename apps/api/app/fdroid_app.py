"""F-Droid display-only suggested version metadata for known public apps."""
from __future__ import annotations

import re
import time
from functools import lru_cache

from app import public_provider_http

_BASE = 'https://f-droid.org/api/v1/packages/'
_DOC = 'https://f-droid.org/docs/All_our_APIs/'
_CMD = re.compile(r'^(?P<verb>f-droid app|تطبيق f-droid)\s*:\s*(?P<id>org[.]fdroid[.]fdroid|org[.]fdroid[.]fdroid[.]privileged)$', re.I | re.ASCII)


@lru_cache(maxsize=6)
def _suggested(package: str, window: int) -> tuple[str, int]:
    result = public_provider_http.get(_BASE + package, {})
    if not isinstance(result, dict) or result.get('packageName') != package:
        raise ValueError('F-Droid package mismatch.')
    code, versions = result.get('suggestedVersionCode'), result.get('packages')
    if type(code) is not int or not 0 < code < 10**11 or not isinstance(versions, list) or not 1 <= len(versions) <= 200:
        raise ValueError('No verified suggested version.')
    rows = [row for row in versions if isinstance(row, dict) and type(row.get('versionCode')) is int and row['versionCode'] == code]
    name = rows[0].get('versionName') if len(rows) == 1 else None
    if not isinstance(name, str) or not re.fullmatch(r'[0-9][0-9A-Za-z.+_-]{0,49}', name):
        raise ValueError('Suggested version name unavailable.')
    return name, code


def lookup(text: str) -> str | None:
    if len(text) > 75 or not (m := _CMD.fullmatch(text.strip())):
        return None
    pkg, ar = m['id'].lower(), m['verb'].lower() == 'تطبيق f-droid'
    try:
        version, code = _suggested(pkg, int(time.monotonic() // 1800))
    except ValueError:
        return 'ما قدرت أتأكد من الإصدار المقترح بسجل F-Droid.' if ar else 'F-Droid suggested version metadata could not be verified for that package.'
    label = 'الإصدار المقترح في الفهرس' if ar else 'Catalog suggested version'
    return f'{pkg} | {label}: {version} ({code})\n{_BASE}{pkg}\n{_DOC}\nSource: F-Droid public display API. Not an app verification or installation recommendation.'
