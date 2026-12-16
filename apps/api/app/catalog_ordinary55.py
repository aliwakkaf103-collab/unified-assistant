"""Fixed public library collection metadata. No branch or circulation rows are fetched."""
from __future__ import annotations

import re

from app import public_provider_http
from app.catalog_common import fail,need
from app.catalog_ckan import exact_public_catalog


def _catalog_note(ar: bool) -> str:
    return 'سجل بيانات فقط، مو فحص للدوام أو توفّر الكتب.' if ar else 'Dataset catalog only, not hours or book availability.'


def _unavailable(ar: bool) -> str:
    return fail(ar,'ما قدرت أتأكد من سجل بيانات المكتبات.', 'The official library dataset catalog entry could not be verified.')


def _ckan_library(text: str, pattern: str, url: str, dataset: str, title: str, record: str, owner: str) -> str | None:
    if not re.fullmatch(pattern+r'[؟?]?',text.strip(),re.I):
        return None
    ar=bool(re.search(r'[\u0600-\u06ff]',text))
    try:
        source=exact_public_catalog(url,dataset,title,record,owner)
    except (TypeError,ValueError):
        return _unavailable(ar)
    return f'{title}\n{source}\n{_catalog_note(ar)}'


def toronto_library_branch_catalog(text: str) -> str | None:
    return _ckan_library(text,r'(toronto library branch dataset|فهرس بيانات فروع مكتبة تورونتو)',
                         'https://ckan0.cf.opendata.inter.prod-toronto.ca/api/3/action/package_show',
                         'toronto-public-library-branch-locations','Toronto Public Library Branch Locations',
                         '8d8f4405-7b90-4264-8607-b27ab63b9359','city-of-toronto')


def boston_public_library_catalog(text: str) -> str | None:
    return _ckan_library(text,r'(boston public libraries dataset|فهرس بيانات مكتبات بوسطن العامة)',
                         'https://data.boston.gov/api/3/action/package_show','public-libraries','Public Libraries',
                         '552df2e4-0db0-4fd6-b20f-4535695f17a4','boston-maps')


def paris_lending_library_catalog(text: str) -> str | None:
    if not re.fullmatch(r'(paris lending library dataset|فهرس مجموعات مكتبات الإعارة في باريس)[؟?]?',text.strip(),re.I):
        return None
    ar=bool(re.search(r'[\u0600-\u06ff]',text))
    dataset='tous-les-documents-des-bibliotheques-de-pret'
    title='Tous les documents des bibliothèques de prêt'
    url=f'https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/{dataset}'
    try:
        data=public_provider_http.get(url,{})
        need(isinstance(data,dict) and data.get('dataset_id')==dataset and data.get('dataset_uid')=='da_v6efl4' and data.get('data_visible') is True)
        metas=data.get('metas')
        need(isinstance(metas,dict) and isinstance(metas.get('default'),dict))
        m=metas['default']
        need(m.get('title')==title and m.get('publisher')=='Direction des Affaires Culturelles - Ville de Paris')
    except (TypeError,ValueError):
        return _unavailable(ar)
    return f'{title}\n{url}\n{_catalog_note(ar)}'


ROUTES=(
    ('toronto-library-branch-catalog',toronto_library_branch_catalog,'City of Toronto Open Data'),
    ('boston-public-library-catalog',boston_public_library_catalog,'Analyze Boston'),
    ('paris-lending-library-catalog',paris_lending_library_catalog,'Paris Data'),
)
