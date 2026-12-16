"""Official economic, vocabulary and statistical catalog references."""
from __future__ import annotations

import re
from datetime import datetime,timezone
from xml.etree import ElementTree

from app import public_provider_http
from app.catalog_common import clean, fail, need, num


def imf_germany_real_gdp(text: str) -> str | None:
    m=re.fullmatch(r'(imf germany real gdp|نمو ألمانيا الحقيقي حسب صندوق النقد)\s*:\s*(20[0-9]{2})',text.strip(),re.I)
    if not m:
        return None
    ar='ألمانيا' in m[1]; year=m[2]
    try:
        need(2000<=int(year)<datetime.now(timezone.utc).year)
        source='https://www.imf.org/external/datamapper/api/v1/NGDP_RPCH/DEU'
        row=public_provider_http.get(source,{})
        value=num(row['values']['NGDP_RPCH']['DEU'][year],-30,50)
    except (ValueError,TypeError,KeyError,IndexError):
        return fail(ar,'ما قدرت أتأكد من معدل نمو تاريخي بهاد العام من صندوق النقد.','A historical IMF value for that year could not be verified.')
    heading='نمو الناتج المحلي الحقيقي لألمانيا، حسب صندوق النقد' if ar else 'Germany real GDP growth, IMF World Economic Outlook series'
    note='قيمة سنوية مرجعية من الجدول، وممكن تتراجع بعد تحديث البيانات.' if ar else 'Historical annual table value, subject to revision.'
    return f'{heading} ({year}): {value:g}%.\n{source}\n{note}'


_RDF='http://www.w3.org/1999/02/22-rdf-syntax-ns#'
_SKOS='http://www.w3.org/2004/02/skos/core#'
_XML_LANG='{http://www.w3.org/XML/1998/namespace}lang'
_EU_HOST='https://publications.europa.eu'


def eu_language_record(text: str) -> str | None:
    m=re.fullmatch(r'(eu language record|معرّف لغة أوروبي)\s*:\s*([a-z]{3})',text.strip(),re.I)
    if not m:
        return None
    ar=m[1].startswith('معرّف'); key=m[2].upper()
    path='/resource/authority/language/'+key
    url=_EU_HOST+path
    try:
        raw=public_provider_http.get(url,{},text=True)
        need(isinstance(raw,str) and len(raw)<=256000 and not re.search(r'<!\s*(?:doctype|entity)\b',raw,re.I))
        root=ElementTree.fromstring(raw)
        need(root.tag==f'{{{_RDF}}}RDF')
        concepts=[n for n in root.findall(f'{{{_RDF}}}Description') if n.get(f'{{{_RDF}}}about') in (url,'http://publications.europa.eu'+path)]
        need(len(concepts)==1)
        concept=concepts[0]
        code=[n.text for n in concept.findall(f'{{{_SKOS}}}notation') if n.get(f'{{{_RDF}}}datatype')=='http://publications.europa.eu/ontology/euvoc#ISO_639_3']
        need(code==[key.lower()])
        labels={}
        for n in concept.findall(f'{{{_SKOS}}}prefLabel'):
            lang=n.get(_XML_LANG)
            if lang in {'ar','en'}:
                need(lang not in labels)
                labels[lang]=clean(n.text,85)
        label=labels.get('ar' if ar else 'en') or labels.get('en')
        need(bool(label))
    except (ValueError,TypeError,ElementTree.ParseError):
        return fail(ar,'ما قدرت أتأكد من سجل اللغة بهاد الرمز.','That language authority record could not be verified.')
    return f'{label} ({key.lower()})\n{url}'


def scb_population_table(text: str) -> str | None:
    if not re.fullmatch(r'(scb sweden population table|فهرس جدول سكان السويد)[؟?]?',text.strip(),re.I):
        return None
    ar='السويد' in text
    source='https://api.scb.se/OV0104/v1/doris/en/ssd/START/BE/BE0101/BE0101A/BefolkManadCKM'
    try:
        row=public_provider_http.get(source,{})
        need(isinstance(row,dict) and isinstance(row.get('variables'),list) and len(row['variables'])==5)
        fields=row['variables']
        need(all(isinstance(x,dict) for x in fields))
        need({x.get('code') for x in fields}=={'Region','Alder','Kon','ContentsCode','Tid'})
        title=clean(row.get('title'),135)
        time=[v for v in fields if v.get('code')=='Tid'][0].get('values')
        need(bool(title) and isinstance(time,list) and 1<=len(time)<=180 and all(isinstance(x,str) and re.fullmatch(r'[0-9]{4}M(?:0[1-9]|1[0-2])',x) for x in time))
        first,last=min(time),max(time)
    except (ValueError,TypeError,IndexError):
        return fail(ar,'ما قدرت أتأكد من بيانات فهرس جدول سكان السويد.','The Sweden population table metadata could not be verified.')
    note='فهرس الجدول والفترة المتاحة فقط، مو عدد السكان.' if ar else 'Table metadata and period only, not a population estimate.'
    return f'{title}: {first.replace("M","-")} – {last.replace("M","-")}\n{source}\n{note}'


ROUTES=(
    ('imf-germany-real-gdp',imf_germany_real_gdp,'IMF World Economic Outlook DataMapper'),
    ('eu-language-record',eu_language_record,'EU Publications Office language authority'),
    ('scb-population-table',scb_population_table,'Statistics Sweden'),
)
