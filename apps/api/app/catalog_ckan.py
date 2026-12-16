"""Public metadata checks for one fixed CKAN dataset. Never follow its data resources."""
from __future__ import annotations

from urllib.parse import urlencode
from uuid import UUID

from app import public_provider_http
from app.catalog_common import need


def exact_public_catalog(url: str, dataset: str, title: str, record: str, owner: str) -> str:
    need(str(UUID(record))==record)
    params={'id':dataset}
    item=public_provider_http.get(url,params)
    need(isinstance(item,dict) and item.get('success') is True)
    meta=item.get('result')
    need(isinstance(meta,dict) and meta.get('title')==title and meta.get('name')==dataset and meta.get('id')==record
         and meta.get('state')=='active' and meta.get('private') is False and meta.get('type')=='dataset')
    org=meta.get('organization')
    need(isinstance(org,dict) and org.get('name')==owner)
    return f'{url}?{urlencode(params)}'
