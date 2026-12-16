"""Public calendar and literary metadata, with no executable or media retrieval."""
from __future__ import annotations

import re
from datetime import date
from xml.etree import ElementTree

from app import public_provider_http
from app.catalog_common import clean,fail,need


def _document(raw: object) -> ElementTree.Element:
    need(isinstance(raw,str) and len(raw)<=256000 and not re.search(r'<!\s*(?:doctype|entity)\b',raw,re.I))
    return ElementTree.fromstring(raw)


def usno_full_moon_month(text: str) -> str | None:
    m=re.fullmatch(r'(usno full moon|مواعيد البدر الفلكية)\s*:\s*([12][0-9]{3})-(0[1-9]|1[0-2])',text.strip(),re.I)
    if not m:
        return None
    ar=m[1].startswith('مواعيد'); y,month=map(int,(m[2],m[3]))
    src='https://aa.usno.navy.mil/api/moon/phases/year'
    try:
        need(1900<=y<=2100)
        row=public_provider_http.get(src,{'year':str(y)})
        need(isinstance(row,dict) and row.get('year')==y and not row.get('error'))
        phases=row.get('phasedata')
        need(isinstance(phases,list) and row.get('numphases')==len(phases) and 45<=len(phases)<=53 and all(isinstance(x,dict) and x.get('year')==y for x in phases))
        selected=[]
        for x in phases:
            if x.get('phase')!='Full Moon' or x.get('month')!=month:
                continue
            day=x.get('day');time=x.get('time')
            need(type(day) is int and isinstance(time,str) and bool(re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',time)))
            selected.append(f'{date(y,month,day)} {time} UT')
        need(len(selected)<=2 and len(set(selected))==len(selected))
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من جدول البدر لهالشهر من المرصد.', 'The USNO full-moon table could not be verified for that month.')
    title='مواعيد البدر الفلكية بالتوقيت العالمي' if ar else 'Astronomical full-moon times (Universal Time)'
    text_value='، '.join(sorted(selected)) if selected else ('ما في بدر مدرج بهالشهر.' if ar else 'No full moon listed for the month.')
    return f'{title} ({y}-{month:02d}): {text_value}\n{src}?year={y}'


_SRU='http://www.loc.gov/zing/srw/'
_DC_OAI='http://www.openarchives.org/OAI/2.0/oai_dc/'
_DC='http://purl.org/dc/elements/1.1/'
_RDF='http://www.w3.org/1999/02/22-rdf-syntax-ns#'
_PG='http://www.gutenberg.org/2009/pgterms/'
_TERMS='http://purl.org/dc/terms/'


def bnf_bibliographic_record(text: str) -> str | None:
    m=re.fullmatch(r'(bnf record|سجل مكتبة فرنسا الوطنية|شو عنوان سجل مكتبة فرنسا الوطنية)\s*:\s*(cb[0-9]{8}[a-z0-9])',text.strip(),re.I)
    if not m:
        return None
    ar='فرنسا' in m[1]; ident=m[2].lower()
    src='https://catalogue.bnf.fr/api/SRU'; path='/ark:/12148/'+ident
    try:
        params={'version':'1.2','operation':'searchRetrieve','query':f'bib.persistentid all "ark:/12148/{ident}"','maximumRecords':1,'recordSchema':'dublincore'}
        root=_document(public_provider_http.get(src,params,text=True))
        need(root.tag==f'{{{_SRU}}}searchRetrieveResponse' and root.findtext(f'{{{_SRU}}}numberOfRecords')=='1')
        entry=root.findall(f'{{{_SRU}}}records/{{{_SRU}}}record/{{{_SRU}}}recordData/{{{_DC_OAI}}}dc')
        need(len(entry)==1)
        refs={n.text for n in entry[0].findall(f'{{{_DC}}}identifier')}
        need(bool(refs & {'http://catalogue.bnf.fr'+path,'https://catalogue.bnf.fr'+path}))
        title=clean(entry[0].findtext(f'{{{_DC}}}title'),150)
        need(bool(title))
    except (ValueError,TypeError,ElementTree.ParseError):
        return fail(ar,'ما قدرت أتأكد من سجل الكتاب بهالمعرّف.', 'That bibliography record could not be verified in the BnF catalog.')
    note='عنوان بس؛ ما تأكدنا إن النسخة متاحة.' if ar else 'Catalog title only, not availability.'
    return f'{title}\nhttps://catalogue.bnf.fr{path}\n{note}'


def gutenberg_ebook_metadata(text: str) -> str | None:
    m=re.fullmatch(r'(gutenberg ebook|كتاب من فهرس غوتنبرغ)\s*:\s*([1-9][0-9]{0,6})',text.strip(),re.I)
    if not m:
        return None
    ar=m[1].startswith('كتاب'); ident=m[2]
    src=f'https://www.gutenberg.org/cache/epub/{ident}/pg{ident}.rdf'
    try:
        root=_document(public_provider_http.get(src,{},text=True))
        need(root.tag==f'{{{_RDF}}}RDF')
        items=root.findall(f'{{{_PG}}}ebook')
        need(len(items)==1 and items[0].get(f'{{{_RDF}}}about')==f'ebooks/{ident}')
        title=clean(items[0].findtext(f'{{{_TERMS}}}title'),130)
        need(bool(title))
    except (ValueError,TypeError,ElementTree.ParseError):
        return fail(ar,'ما قدرت أتأكد من رقم الكتاب بفهرس غوتنبرغ.', 'That Project Gutenberg ebook identifier could not be verified.')
    note='بيانات الفهرس فقط، بدون تنزيل أو تأكيد حقوق الاستعمال ببلد معيّن.' if ar else 'Catalog metadata only, no download or territorial rights claim.'
    return f'{title} ({ident})\nhttps://www.gutenberg.org/ebooks/{ident}\n{note}'


ROUTES=(
    ('usno-full-moon-month',usno_full_moon_month,'U.S. Naval Observatory astronomical calendar'),
    ('bnf-record',bnf_bibliographic_record,'Bibliothèque nationale de France'),
    ('gutenberg-ebook',gutenberg_ebook_metadata,'Project Gutenberg catalog'),
)
