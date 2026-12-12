"""DataCite metadata for an exact public Zenodo DOI, no file retrieval."""
from __future__ import annotations

import re
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_API = 'https://api.datacite.org/dois/'
_CMD = re.compile(r'^(?P<verb>datacite doi|معرّف داتاسايت)\s*:\s*(?P<doi>10[.]5281/zenodo[.][1-9][0-9]{0,11})$', re.I)


@lru_cache(maxsize=128)
def _metadata(doi: str) -> tuple[str, int]:
    payload = public_provider_http.get(_API + doi, {})
    item = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(item, dict) or item.get('type') != 'dois' or item.get('id') != doi:
        raise ValueError('DataCite DOI mismatch.')
    fields = item.get('attributes')
    if not isinstance(fields, dict) or fields.get('doi') != doi or fields.get('state') != 'findable':
        raise ValueError('No exact findable DataCite DOI.')
    titles, year = fields.get('titles'), fields.get('publicationYear')
    if not isinstance(titles, list) or not 1 <= len(titles) <= 30 or type(year) is not int or not 1000 <= year <= 2999:
        raise ValueError('DataCite metadata unavailable.')
    for entry in titles:
        if isinstance(entry, dict) and not entry.get('titleType') and isinstance(value := entry.get('title'), str):
            if title := safe_provider_label(value, 180):
                return title, year
    raise ValueError('DataCite primary title unavailable.')


def lookup(text: str) -> str | None:
    if len(text) > 75 or not (m := _CMD.fullmatch(text.strip())):
        return None
    doi, ar = m['doi'].lower(), m['verb'] == 'معرّف داتاسايت'
    try:
        title, year = _metadata(doi)
    except ValueError:
        return 'ما قدرت أتأكد من سجل المعرّف العام على DataCite.' if ar else 'DataCite did not provide a verified public record for that exact DOI.'
    return f'{title} | {year}\n{_API}{doi}\n' + ('المصدر: DataCite' if ar else 'Source: DataCite. Catalog metadata only.')
