"""One fixed public Finnish library subject reference, not a library/account search."""
from __future__ import annotations

import re

from app import public_provider_http
from app.catalog_common import fail, need

_SOURCE = 'https://api.finto.fi/rest/v1/yso/data'
_CONCEPT = 'http://www.yso.fi/onto/yso/p2787'
_SCHEME = 'http://www.yso.fi/onto/yso/'
_REFERENCE = 'https://finto.fi/yso/en/page/p2787'
_PATTERN = re.compile(r'(finto libraries subject reference|مرجع موضوع المكتبات بفنتو)[؟?]?', re.I)


def finto_libraries_reference(text: str) -> str | None:
    if not _PATTERN.fullmatch(text.strip()):
        return None
    ar = bool(re.search(r'[\u0600-\u06ff]', text))
    try:
        data = public_provider_http.get(_SOURCE, {'uri': _CONCEPT, 'format': 'application/ld+json'})
        graph = data.get('graph') if isinstance(data, dict) else None
        need(isinstance(graph, list) and 0 < len(graph) <= 128)
        selected = [row for row in graph if isinstance(row, dict) and row.get('uri') == _CONCEPT]
        need(len(selected) == 1)
        concept = selected[0]
        node_types = concept.get('type')
        need(isinstance(node_types, list) and 'skos:Concept' in node_types)
        need(concept.get('inScheme') == {'uri': _SCHEME})
        labels = concept.get('prefLabel')
        need(isinstance(labels, list) and 0 < len(labels) <= 12)
        for lang, expected in (('en', 'libraries'), ('fi', 'kirjastot')):
            need([item.get('value') for item in labels if isinstance(item, dict) and item.get('lang') == lang] == [expected])
    except (TypeError, ValueError):
        return fail(ar, 'ما قدرت أتأكد من مرجع المكتبات بفنتو.', 'The Finto library subject reference could not be verified.')
    note = ('مرجع تصنيف فقط، مو بحث عن فروع المكتبات أو توفر الكتب.' if ar else
            'Subject vocabulary reference only, not a branch search or book availability check.')
    return f'libraries / kirjastot (YSO, p2787)\n{_REFERENCE}\n{note}'


ROUTES = (('finto-yso-libraries-reference', finto_libraries_reference, 'National Library of Finland Finto'),)
