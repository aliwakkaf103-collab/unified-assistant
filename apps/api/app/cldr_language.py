"""Unicode CLDR language display names in a pinned data release."""
from __future__ import annotations

import re
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_RELEASE = '48.2.0'
_REPO = f'https://raw.githubusercontent.com/unicode-org/cldr-json/{_RELEASE}/'
_DATA = _REPO + 'cldr-json/cldr-localenames-full/main/'
_CMD = re.compile(r'^(?P<verb>cldr language|اسم لغة cldr)\s*:\s*(?P<code>[a-z]{2,3}) (?P<locale>ar|en|fr)$', re.I | re.ASCII)


@lru_cache(maxsize=3)
def _list(locale: str) -> dict:
    raw = public_provider_http.get(f'{_DATA}{locale}/languages.json', {})
    main = raw.get('main') if isinstance(raw, dict) else None
    entry = main.get(locale) if isinstance(main, dict) else None
    identity = entry.get('identity') if isinstance(entry, dict) else None
    if not isinstance(identity, dict) or identity.get('language') != locale:
        raise ValueError('CLDR locale mismatch.')
    display = entry.get('localeDisplayNames')
    langs = display.get('languages') if isinstance(display, dict) else None
    if not isinstance(langs, dict) or not 1 <= len(langs) <= 2500:
        raise ValueError('CLDR language table unavailable.')
    return langs


def lookup(text: str) -> str | None:
    if len(text) > 60 or not (m := _CMD.fullmatch(text.strip())):
        return None
    code, locale, ar = m['code'].lower(), m['locale'].lower(), m['verb'].lower() == 'اسم لغة cldr'
    unavailable = 'ما قدرت أتأكد من اسم اللغة بهالإصدار واللغة المحددة.' if ar else 'A matching CLDR language display name could not be verified in that locale.'
    try:
        value = _list(locale).get(code)
    except ValueError:
        return unavailable
    if not isinstance(value, str) or not (label := safe_provider_label(value, 125)):
        return unavailable
    return f'{label} | {code} ({locale})\nSource: Unicode CLDR {_RELEASE}, Unicode License v3.\n{_REPO}LICENSE'
