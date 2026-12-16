"""Three fixed, public archive references; no download, execution or private projects."""
from __future__ import annotations

import re
from datetime import date

from app import public_provider_http
from app.catalog_common import clean,fail,need


def osf_open_education_example(text: str) -> str | None:
    if not re.fullmatch(r'(osf open science education example|سجل مشروع تعليم العلم المفتوح)[؟?]?',text.strip(),re.I):
        return None
    ar='تعليم' in text
    src='https://api.osf.io/v2/nodes/w6fkz/'
    try:
        row=public_provider_http.get(src,{})
        node=row['data']
        need(isinstance(node,dict) and node.get('id')=='w6fkz' and node.get('type')=='nodes')
        attributes=node['attributes']
        need(isinstance(attributes,dict) and attributes.get('public') is True and attributes.get('category')=='project')
        title=clean(attributes.get('title'),135)
        need(bool(title))
    except (ValueError,TypeError,KeyError):
        return fail(ar,'ما قدرت أتأكد من سجل المشروع التعليمي العام.', 'The public open-science education project could not be verified.')
    note='عنوان مشروع تعليمي عام فقط، بدون حساب أو ملفات.' if ar else 'Public education project title only; no account or files accessed.'
    return f'{title} (OSF w6fkz)\nhttps://osf.io/w6fkz/\n{note}'


def zenodo_scipy_reference(text: str) -> str | None:
    if not re.fullmatch(r'(zenodo scipy 1[.]11[.]4|مرجع ساي باي 1[.]11[.]4 على زينودو)[؟?]?',text.strip(),re.I):
        return None
    ar='زينودو' in text
    url='https://zenodo.org/api/records/10155614'
    try:
        row=public_provider_http.get(url,{})
        need(isinstance(row,dict) and row.get('id')==10155614 and row.get('doi')=='10.5281/zenodo.10155614')
        data=row['metadata']
        need(isinstance(data,dict) and data.get('version')=='v1.11.4')
        title=clean(data.get('title'),100)
        stamp=data.get('publication_date')
        need(bool(title) and isinstance(stamp,str) and bool(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',stamp)))
        day=date.fromisoformat(stamp)
    except (ValueError,TypeError,KeyError):
        return fail(ar,'ما قدرت أتأكد من مرجع الإصدار المؤرشف على زينودو.', 'The exact SciPy citation could not be verified in Zenodo.')
    note='مرجع الإصدار فقط، ما نزلنا أو شغّلنا برنامج.' if ar else 'Release citation only; no software downloaded or run.'
    return f'{title} ({day})\nhttps://zenodo.org/records/10155614\n{note}'


def swh_scipy_origin_metadata(text: str) -> str | None:
    if not re.fullmatch(r'(software heritage scipy origin|سجل أصل ساي باي بأرشيف البرمجيات)[؟?]?',text.strip(),re.I):
        return None
    ar='البرمجيات' in text
    source='https://archive.softwareheritage.org/api/1/origin/https://github.com/scipy/scipy/get/'
    try:
        row=public_provider_http.get(source,{})
        need(isinstance(row,dict) and row.get('url')=='https://github.com/scipy/scipy')
        visit_types=row.get('visit_types')
        need(isinstance(visit_types,list) and 'git' in visit_types)
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من مرجع أصل المستودع العام بأرشيف البرمجيات.', 'The public SciPy repository origin could not be verified in Software Heritage.')
    note='بيانات مرجع الأصل العام فقط، مو تنزيل أو تحقق من آخر نسخة.' if ar else 'Public origin metadata only, not a download or verification of the latest code.'
    return f'SciPy (Software Heritage repository origin)\n{source}\n{note}'


ROUTES=(
    ('osf-education-project',osf_open_education_example,'Open Science Framework public project catalog'),
    ('zenodo-scipy-reference',zenodo_scipy_reference,'Zenodo citation catalog'),
    ('swh-scipy-origin',swh_scipy_origin_metadata,'Software Heritage origin catalog'),
)
