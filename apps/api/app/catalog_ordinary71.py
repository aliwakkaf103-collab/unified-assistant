"""One fixed catalogue metadata lookup; no catalogue download or art search."""
from __future__ import annotations

import re

from app import public_provider_http
from app.catalog_common import fail, need

_DATASET_ID = '5b448216a3a729752eb11d6f'
_DATASET_SLUG = 'collections-des-musees-de-france-base-joconde'
_TITLE = 'Collections des musées de France : base Joconde'
_PUBLISHER = 'Ministère de la Culture'
_ORGANIZATION_SLUG = 'ministere-de-la-culture-et-de-la-communication'
_SOURCE = f'https://www.data.gouv.fr/api/1/datasets/{_DATASET_SLUG}/'
_REFERENCE = f'https://www.data.gouv.fr/datasets/{_DATASET_SLUG}'
_PATTERN = re.compile(r'(france joconde museum dataset|فهرس بيانات متاحف فرنسا جوكوند)[؟?]?', re.I)


def france_joconde_catalog(text: str) -> str | None:
    if not _PATTERN.fullmatch(text.strip()):
        return None
    ar = bool(re.search(r'[\u0600-\u06ff]', text))
    try:
        meta = public_provider_http.get(_SOURCE, {})
        need(isinstance(meta, dict) and meta.get('id') == _DATASET_ID and meta.get('slug') == _DATASET_SLUG)
        need(meta.get('title') == _TITLE and meta.get('page') == _REFERENCE and meta.get('private') is False)
        publisher = meta.get('organization')
        need(isinstance(publisher, dict) and publisher.get('name') == _PUBLISHER and publisher.get('slug') == _ORGANIZATION_SLUG)
        resources = meta.get('resources')
        need(isinstance(resources, list) and 0 < len(resources) <= 100)
        csv = [r for r in resources if isinstance(r, dict) and r.get('title') == 'base-joconde.csv']
        need(len(csv) == 1 and csv[0].get('format') == 'csv' and csv[0].get('type') == 'main')
    except (TypeError, ValueError):
        return fail(ar, 'ما قدرت أتأكد من فهرس بيانات جوكوند الرسمي.', 'The official Joconde dataset record could not be verified.')
    note = ('الناشر: وزارة الثقافة الفرنسية. السجل يدرج ملف CSV؛ ما نزلته وما بحثت عن أعمال منفردة.' if ar else
            'Publisher: French Ministry of Culture. The record lists a CSV; it was not downloaded or searched for individual works.')
    return f'{_TITLE}\n{_REFERENCE}\n{note}'


ROUTES = (('france-joconde-dataset-catalog', france_joconde_catalog, 'France Open Data Catalog'),)
