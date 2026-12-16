"""Fixed public environment catalog records, not downloads or forecasts."""
from __future__ import annotations

import re

from app import public_provider_http
from app.catalog_common import fail,need
from app.catalog_static_page import fixed_document_reference


def melbourne_garden_inventory_catalog(text: str) -> str | None:
    if not re.fullmatch(r'(melbourne garden inventory catalog|فهرس جرد أحواض حدائق ملبورن)[؟?]?',text.strip(),re.I):
        return None
    ar=bool(re.search(r'[\u0600-\u06ff]',text))
    dataset='renewals-for-nature-city-of-melbourne-garden-bed-inventory-2024'
    title='Renewals for Nature: City of Melbourne garden bed inventory 2024'
    url=f'https://data.melbourne.vic.gov.au/api/explore/v2.1/catalog/datasets/{dataset}'
    try:
        meta=public_provider_http.get(url,{})
        need(isinstance(meta,dict) and meta.get('dataset_id')==dataset and meta.get('dataset_uid')=='da_hz1ujx' and meta.get('data_visible') is True)
        attrs=meta.get('metas')
        need(isinstance(attrs,dict) and isinstance(attrs.get('default'),dict))
        item=attrs['default']
        need(item.get('title')==title and item.get('publisher')=='data.melbourne.vic.gov.au')
    except (TypeError,ValueError):
        return fail(ar,'ما قدرت أتأكد من سجل جرد الحدائق.', 'The Melbourne garden inventory catalog record could not be verified.')
    return f'{title}\n{url}'


def metoffice_haduk_grid_reference(text: str) -> str | None:
    url='https://www.metoffice.gov.uk/research/climate/maps-and-data/data/haduk-grid/datasets'
    return fixed_document_reference(text,r'(met office haduk grid reference|مرجع بيانات هاد يو كي غريد المناخية)',
                                    url,'HadUK-Grid Datasets - Met Office','HadUK-Grid Datasets (Met Office)',expected_og_url=url)


ROUTES=(
    ('melbourne-garden-inventory-catalog',melbourne_garden_inventory_catalog,'City of Melbourne Open Data'),
    ('metoffice-haduk-grid-reference',metoffice_haduk_grid_reference,'UK Met Office'),
)
