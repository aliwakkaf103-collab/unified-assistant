"""Read one exact, official Socrata metadata record without its data rows."""
from __future__ import annotations

import re

from app import public_provider_http
from app.catalog_common import fail,need


def exact_socrata_catalog(text: str, pattern: str, url: str, record: str, title: str, group: str) -> str | None:
    if not re.fullmatch(pattern+r'[؟?]?',text.strip(),re.I):
        return None
    ar=bool(re.search(r'[\u0600-\u06ff]',text))
    try:
        meta=public_provider_http.get(url,{})
        need(isinstance(meta,dict) and meta.get('id')==record and meta.get('name')==title
             and meta.get('category')==group and meta.get('publicationStage')=='published'
             and meta.get('provenance')=='official' and meta.get('viewType')=='tabular')
    except (TypeError,ValueError):
        return fail(ar,'ما قدرت أتأكد من سجل مجموعة البيانات.', 'The official dataset catalog record could not be verified.')
    summary='سجل مجموعة بيانات، بدون قراءة الصفوف.' if ar else 'Dataset catalog only, no rows read.'
    return f'{title} ({record})\n{url}\n{summary}'
