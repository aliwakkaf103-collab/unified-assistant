"""Exact public European civic dataset metadata, without visits or location records."""
from __future__ import annotations

import re

from app.catalog_ckan import exact_public_catalog
from app.catalog_common import fail


def _record(text: str, pattern: str, url: str, dataset: str, title: str, identity: str, owner: str, label: str) -> str | None:
    if not re.fullmatch(pattern+r'[؟?]?',text.strip(),re.I):
        return None
    ar=bool(re.search(r'[\u0600-\u06ff]',text))
    try:
        source=exact_public_catalog(url,dataset,title,identity,owner)
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من سجل بيانات البلدية.', 'The official civic dataset record could not be verified.')
    note='سجل مجموعة البيانات فقط، بدون قراءة الصفوف.' if ar else 'Dataset catalog only, no data rows or opening hours checked.'
    return f'{title} ({label})\n{source}\n{note}'


def dublin_libraries_catalog(text: str) -> str | None:
    return _record(text,r'(dublin city libraries dataset|فهرس بيانات مكتبات دبلن)',
                   'https://data.gov.ie/api/3/action/package_show','dublin-city-libraries','Libraries DCC',
                   '208ebdaa-93a2-400e-8007-2a75ce8cd13b','dublin-city-council','Dublin City Council')


def barcelona_museum_data_catalog(text: str) -> str | None:
    return _record(text,r'(barcelona museums dataset|فهرس بيانات متاحف برشلونة)',
                   'https://opendata-ajuntament.barcelona.cat/data/api/3/action/package_show','dades-museus-exposicions',
                   "Museums and exhibitions' data of the city of Barcelona",'d3d4ec97-2a74-40aa-a54d-dcad7de3dee6',
                   'cultura-i-oci','Open Data Barcelona')


ROUTES=(
    ('dublin-city-libraries-catalog',dublin_libraries_catalog,'Ireland Open Data'),
    ('barcelona-museum-data-catalog',barcelona_museum_data_catalog,'Open Data Barcelona'),
)
