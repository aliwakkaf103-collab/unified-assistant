"""New public table-catalog records from national statistical publishers."""
from __future__ import annotations

import re

from app import public_provider_http
from app.catalog_common import clean,fail,need


def ssb_population_metadata(text: str) -> str | None:
    if not re.fullmatch(r'(ssb norway population table|فهرس جدول سكان النرويج)[؟?]?',text.strip(),re.I):
        return None
    ar='النرويج' in text
    url='https://data.ssb.no/api/pxwebapi/v2/tables/07459'
    try:
        row=public_provider_http.get(url,{'lang':'en'})
        need(isinstance(row,dict) and row.get('id')=='07459' and row.get('source')=='Statistics Norway' and row.get('category')=='public')
        need(row.get('timeUnit')=='Annual' and row.get('language')=='en')
        caption=clean(row.get('label'),140)
        first,last=row.get('firstPeriod'),row.get('lastPeriod')
        need(bool(caption) and all(isinstance(v,str) and re.fullmatch('[12][0-9]{3}',v) for v in (first,last)) and first<=last)
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من فهرس جدول السكان النرويجي.','The Norway population table metadata could not be verified.')
    note='فهرس وفترة الجدول فقط، مو عدد السكان.' if ar else 'Table metadata and available years only, not a population total.'
    return f'{caption} ({first}–{last})\n{url}?lang=en\n{note}'


def poland_territorial_subject(text: str) -> str | None:
    if not re.fullmatch(r'(poland territorial statistics catalog|فهرس التقسيمات الإحصائية البولندية)[؟?]?',text.strip(),re.I):
        return None
    ar='البولندية' in text
    url='https://bdl.stat.gov.pl/api/v1/subjects/K1'
    try:
        row=public_provider_http.get(url,{'lang':'en'})
        need(isinstance(row,dict))
        item=row.get('data',row)
        need(isinstance(item,dict) and item.get('id')=='K1')
        attributes=item.get('attributes',item)
        need(isinstance(attributes,dict) and attributes.get('name')=='TERRITORIAL DIVISION')
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من بند التقسيمات بفهرس بولندا.','The Polish territorial-statistics subject could not be verified.')
    title='التقسيمات الإقليمية، بند بإحصاءات بولندا' if ar else 'Territorial division, Statistics Poland catalog subject'
    note='تصنيف بالفهرس، مو خريطة حدود أو رقم سكاني.' if ar else 'Catalog subject, not a boundary or population claim.'
    return f'{title} (K1)\n{url}?lang=en\n{note}'


ROUTES=(
    ('ssb-population-table',ssb_population_metadata,'Statistics Norway'),
    ('poland-territorial-subject',poland_territorial_subject,'Statistics Poland Local Data Bank'),
)
