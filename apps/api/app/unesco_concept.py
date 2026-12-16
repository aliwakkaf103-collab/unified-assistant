"""UNESCO Thesaurus preferred label by exact concept ID and language."""
from __future__ import annotations

import re
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_API = 'https://vocabularies.unesco.org/sparql'
_GRAPH = 'http://vocabularies.unesco.org/thesaurus/'
_INFO = 'https://vocabularies.unesco.org/en/about'
_LICENSE = 'https://creativecommons.org/licenses/by-sa/3.0/igo/'
_CMD = re.compile(r'^(?P<verb>unesco concept|مصطلح unesco)\s*:\s*concept(?P<id>[1-9][0-9]{0,5}) (?P<lang>ar|en|fr)$', re.I | re.ASCII)


@lru_cache(maxsize=128)
def _preferred(ident: str, lang: str) -> str:
    query = (f'SELECT ?label WHERE {{ GRAPH <{_GRAPH}> {{ <{_GRAPH}concept{ident}> '
             f'<http://www.w3.org/2004/02/skos/core#prefLabel> ?label . FILTER (LANG(?label) = "{lang}") }} }} LIMIT 2')
    row = public_provider_http.get(_API, {'query': query})
    results = row.get('results') if isinstance(row, dict) else None
    bindings = results.get('bindings') if isinstance(results, dict) else None
    if not isinstance(bindings, list) or len(bindings) != 1 or not isinstance(bindings[0], dict):
        raise ValueError('No exact UNESCO language label.')
    label = bindings[0].get('label')
    if not isinstance(label, dict) or label.get('type') != 'literal' or label.get('xml:lang') != lang:
        raise ValueError('UNESCO result language mismatch.')
    text = label.get('value')
    if not isinstance(text, str) or not (text := safe_provider_label(text, 150)):
        raise ValueError('UNESCO label unavailable.')
    return text


def lookup(text: str) -> str | None:
    if len(text) > 60 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ident, lang, ar = m['id'], m['lang'].lower(), m['verb'].lower() == 'مصطلح unesco'
    try:
        label = _preferred(ident, lang)
    except ValueError:
        return 'ما قدرت أتأكد من المصطلح بهاللغة من قاموس UNESCO.' if ar else 'A matching UNESCO Thesaurus label could not be verified for that language.'
    return f'{label} | concept{ident} ({lang})\n{_INFO}\nSource: UNESCO Thesaurus, CC BY-SA 3.0 IGO: {_LICENSE}'
