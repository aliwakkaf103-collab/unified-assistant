"""Additional aggregated public catalog stats; no personal or post-level data."""
from __future__ import annotations

import re
from datetime import datetime,timezone

from app import public_provider_http
from app.catalog_common import fail,need


def stackoverflow_site_stats(text: str) -> str | None:
    if not re.fullmatch(r'(stackoverflow site stats|إحصاءات موقع ستاك أوفرفلو)[؟?]?',text.strip(),re.I):
        return None
    ar='إحصاءات' in text
    source='https://api.stackexchange.com/2.3/info'
    try:
        row=public_provider_http.get(source,{'site':'stackoverflow'})
        need(isinstance(row,dict) and isinstance(row.get('items'),list) and len(row['items'])==1 and isinstance(row['items'][0],dict) and row.get('has_more') is False)
        item=row['items'][0]
        q,a=item.get('total_questions'),item.get('total_answers')
        need(all(type(v) is int and 0<v<=1_000_000_000 for v in (q,a)))
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من إحصاءات الموقع من المصدر.', 'Stack Overflow aggregate stats could not be verified.')
    overview=f'{q:,} سؤال و{a:,} جواب' if ar else f'{q:,} questions and {a:,} answers'
    return f'Stack Overflow: {overview}\n{source}?site=stackoverflow'


def osm_library_tags(text: str) -> str | None:
    if not re.fullmatch(r'(osm library tag count|عدد وسوم المكتبات بأوبن ستريت ماب)[؟?]?',text.strip(),re.I):
        return None
    ar='المكتبات' in text
    source='https://taginfo.openstreetmap.org/api/4/tag/stats'
    expected=source+'?key=amenity&value=library'
    try:
        row=public_provider_http.get(source,{'key':'amenity','value':'library'})
        need(isinstance(row,dict) and row.get('url')==expected and isinstance(row.get('data'),list) and len(row['data'])==4 and all(isinstance(x,dict) for x in row['data']))
        stamp=row.get('data_until')
        need(isinstance(stamp,str) and bool(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z',stamp)))
        observed=datetime.fromisoformat(stamp.replace('Z','+00:00'))
        need(-60<=(datetime.now(timezone.utc)-observed).total_seconds()<=5*86400)
        counts={x.get('type'):x.get('count') for x in row['data']}
        need(counts.keys()=={'all','nodes','ways','relations'} and all(type(v) is int and 0<=v<=10_000_000 for v in counts.values()))
        need(counts['all']==counts['nodes']+counts['ways']+counts['relations'])
    except (ValueError,TypeError,OverflowError):
        return fail(ar,'ما قدرت أتأكد من عداد وسوم المكتبات.', 'The Taginfo library tag count could not be verified.')
    note='عدد عناصر موسومة على الخريطة، مو عدد مكتبات مفتوحة.' if ar else 'Tagged map objects, not a count of open libraries.'
    return f'amenity=library: {counts["all"]:,} ({observed.date()} UTC)\n{expected}\n{note}'


ROUTES=(
    ('stackoverflow-site-stats',stackoverflow_site_stats,'Stack Exchange aggregate API'),
    ('osm-library-tag-count',osm_library_tags,'OpenStreetMap Taginfo'),
)
