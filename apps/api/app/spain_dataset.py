"""Datos.gob.es public CC BY 4.0 catalog title by exact dataset slug."""
from __future__ import annotations

import re
import time
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_BASE = 'https://datos.gob.es/apidata/catalog/dataset/'
_CATALOG = 'https://datos.gob.es/catalogo/'
_LICENCE = 'http://publications.europa.eu/resource/authority/licence/CC_BY_4_0'
_CMD = re.compile(r'^(?P<verb>spain dataset|بيانات إسبانية)\s*:\s*(?P<id>[ae][0-9]{8}(?:-[a-z0-9]+){2,18}) (?P<lang>es|en)$', re.I | re.ASCII)


@lru_cache(maxsize=128)
def _title(ident: str, lang: str, window: int) -> str:
    answer = public_provider_http.get(f'{_BASE}{ident}.json', {})
    result = answer.get('result') if isinstance(answer, dict) else None
    rows = result.get('items') if isinstance(result, dict) else None
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(row := rows[0], dict):
        raise ValueError('No exact Spanish catalog result.')
    if row.get('_about') != _CATALOG + ident or row.get('license') != _LICENCE:
        raise ValueError('No matching CC BY 4.0 catalog entry.')
    titles = row.get('title')
    if not isinstance(titles, list) or len(titles) > 20:
        raise ValueError('Catalog localizations unavailable.')
    names = [value['_value'] for value in titles if isinstance(value, dict) and value.get('_lang') == lang and isinstance(value.get('_value'), str)]
    if len(names) != 1 or not (title := safe_provider_label(names[0], 180)):
        raise ValueError('No exact localized catalog title.')
    return title


def lookup(text: str) -> str | None:
    if len(text) > 165 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, lang, ar = m['id'].lower(), m['lang'].lower(), m['verb'] == 'بيانات إسبانية'
    try:
        title = _title(ident, lang, int(time.monotonic() // 1800))
    except ValueError:
        return 'ما قدرت أتأكد من سجل بيانات مطابق بهاللغة.' if ar else 'An exact Spanish public dataset title could not be verified in that language.'
    return f'{title} ({lang})\n{_CATALOG}{ident}\nSource: Datos.gob.es catalog metadata. Dataset licence: CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/).'
