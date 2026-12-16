"""Public city dataset catalog metadata only, never underlying rows or user text."""
from __future__ import annotations

from app.catalog_socrata import exact_socrata_catalog
from app.catalog_static_page import fixed_document_reference


def chicago_park_catalog(text: str) -> str | None:
    return exact_socrata_catalog(text,r'(chicago parks boundaries dataset|فهرس حدود حدائق شيكاغو)',
                             'https://data.cityofchicago.org/api/views/ej32-qgdr','ej32-qgdr',
                             'Parks - Chicago Park District Park Boundaries (current)','Parks & Recreation')


def seattle_library_checkouts_catalog(text: str) -> str | None:
    return exact_socrata_catalog(text,r'(seattle public library checkouts dataset|فهرس إعارات مكتبة سياتل)',
                             'https://data.seattle.gov/api/views/tmmm-ytt6','tmmm-ytt6',
                             'Checkouts by Title','Community and Culture')


def baltimore_tree_canopy_catalog(text: str) -> str | None:
    url='https://data.baltimorecity.gov/datasets/bniajfi::percent-of-area-covered-by-trees-community-statistical-area'
    return fixed_document_reference(text,r'(baltimore tree canopy dataset|مرجع بيانات الغطاء الشجري في بالتيمور)',
                                    url,'Percent of Area Covered by Trees',
                                    'Percent of Area Covered by Trees (Baltimore dataset catalog)',expected_og_url=url)


ROUTES=(
    ('chicago-park-boundaries-catalog',chicago_park_catalog,'City of Chicago Data Portal'),
    ('seattle-library-checkouts-catalog',seattle_library_checkouts_catalog,'City of Seattle Open Data'),
    ('baltimore-tree-canopy-catalog',baltimore_tree_canopy_catalog,'Baltimore City Open Data'),
)
