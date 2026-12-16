"""Exact release packaging metadata from Maven Central for selected artifacts."""
from __future__ import annotations

import re
from functools import lru_cache

from app import public_provider_http

_API = 'https://search.maven.org/solrsearch/select'
_DOC = 'https://central.sonatype.org/search/rest-api-guide/'
_COORDS = {'jackson-databind': 'com.fasterxml.jackson.core', 'junit-jupiter-api': 'org.junit.jupiter', 'commons-lang3': 'org.apache.commons'}
_CMD = re.compile(r'^(?P<verb>maven version|نسخة maven)\s*:\s*(?P<artifact>jackson-databind|junit-jupiter-api|commons-lang3) (?P<version>[0-9]{1,4}(?:[.][0-9]{1,4}){1,2})$', re.I)


@lru_cache(maxsize=128)
def _packaging(artifact: str, version: str) -> str:
    group = _COORDS[artifact]
    q = f'g:{group} AND a:{artifact} AND v:{version}'
    payload = public_provider_http.get(_API, {'q': q, 'rows': 2, 'wt': 'json'})
    response = payload.get('response') if isinstance(payload, dict) else None
    if not isinstance(response, dict) or type(response.get('numFound')) is not int or response['numFound'] != 1:
        raise ValueError('Maven Central record unavailable.')
    docs = response.get('docs')
    if not isinstance(docs, list) or len(docs) != 1 or not isinstance(row := docs[0], dict):
        raise ValueError('Maven Central response malformed.')
    if (row.get('g'), row.get('a'), row.get('v')) != (group, artifact, version) or row.get('p') != 'jar':
        raise ValueError('No verified exact artifact release.')
    return 'jar'


def lookup(text: str) -> str | None:
    if len(text) > 65 or not (m := _CMD.fullmatch(text.strip())):
        return None
    artifact, version, ar = m['artifact'].lower(), m['version'], m['verb'].lower() == 'نسخة maven'
    try:
        packaging = _packaging(artifact, version)
    except ValueError:
        return 'ما قدرت أتأكد من سجل هالنسخة على Maven Central.' if ar else 'Maven Central did not provide a verified record for that exact release.'
    note = 'المصدر: Maven Central. معلومات الفهرس فقط.' if ar else 'Source: Maven Central. Registry metadata only, not a safety assessment.'
    return f'{_COORDS[artifact]}:{artifact}:{version} | {packaging}\n{_DOC}\n{note}'
