"""Public UK National Data Library dataset title and publisher by exact slug."""
from __future__ import annotations

import re
import time
from functools import lru_cache
from urllib.parse import urlencode

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_API = 'https://ckan.publishing.service.gov.uk/api/action/package_show'
_OGL = 'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/'
_CMD = re.compile(r'^(?P<verb>uk dataset|بيانات بريطانية)\s*:\s*(?P<slug>[a-z0-9]+(?:-[a-z0-9]+)+)$', re.I | re.ASCII)


@lru_cache(maxsize=128)
def _metadata(slug: str, window: int) -> tuple[str, str]:
    payload = public_provider_http.get(_API, {'id': slug})
    if not isinstance(payload, dict) or payload.get('success') is not True:
        raise ValueError('No successful CKAN catalog response.')
    item = payload.get('result')
    if (not isinstance(item, dict) or item.get('name') != slug or item.get('state') != 'active' or
            item.get('private') is not False or item.get('unpublished') is not False or item.get('license_id') != 'uk-ogl'):
        raise ValueError('No matching public OGL listing.')
    organization = item.get('organization')
    fields = item.get('title'), organization.get('title') if isinstance(organization, dict) else None
    cleaned = tuple(safe_provider_label(v, 145) if isinstance(v, str) else '' for v in fields)
    if not all(cleaned):
        raise ValueError('Catalog fields missing.')
    return cleaned[0], cleaned[1]


def lookup(text: str) -> str | None:
    if len(text) > 110 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ar, slug = m['verb'] == 'بيانات بريطانية', m['slug'].lower()
    try:
        title, publisher = _metadata(slug, int(time.monotonic() // 1800))
    except ValueError:
        return 'ما قدرت أتأكد من سجل بيانات عام مطابق بهاد الاسم.' if ar else 'An exact public UK dataset catalog record could not be verified.'
    source = 'المصدر: National Data Library. سجل الفهرس فقط.' if ar else 'Source: National Data Library. Catalog listing only.'
    return f'{title} | {publisher}\n{_API}?{urlencode({"id": slug})}\n{source}\nOpen Government Licence v3.0: {_OGL}'
