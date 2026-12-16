"""Exact consumer and educational catalog references, without purchase actions."""
from __future__ import annotations

import re
from datetime import date,datetime
from urllib.parse import urlencode,urlsplit

from app import public_provider_http
from app.catalog_common import clean,fail,need,price


def energy_star_fridge(text: str) -> str | None:
    m=re.fullmatch(r'(energy star fridge|ثلاجة بسجل إنرجي ستار|شو استهلاك ثلاجة إنرجي ستار)\s*:\s*([1-9][0-9]{5,9})',text.strip(),re.I)
    if not m:
        return None
    ar='إنرجي ستار' in m[1]; ident=m[2]
    url='https://data.energystar.gov/resource/p5st-her9.json'
    params={'pd_id':ident,'$limit':2,'$select':'pd_id,brand_name,model_number,annual_energy_use_kwh_yr,date_qualified'}
    try:
        rows=public_provider_http.get(url,params)
        need(isinstance(rows,list) and len(rows)==1 and isinstance(rows[0],dict))
        row=rows[0]
        need(str(row.get('pd_id'))==ident)
        brand,model=clean(row.get('brand_name'),65),clean(row.get('model_number'),80)
        use=price(row.get('annual_energy_use_kwh_yr'),1,3500)
        stamp=row.get('date_qualified')
        need(bool(brand) and bool(model) and isinstance(stamp,str) and bool(re.match(r'^[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T|$)',stamp)))
        certified=date.fromisoformat(stamp[:10])
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من رقم الثلاجة بسجل إنرجي ستار.', 'That refrigerator catalog ID could not be verified in ENERGY STAR.')
    note='استهلاك سنوي مدرج بالسجل؛ مو قيمة فاتورتك أو تأكيد توافر الموديل.' if ar else 'Listed annual energy use; not a utility-bill estimate or product availability.'
    return f'{brand} {model} ({ident}): {use} kWh/year ({certified}).\n{url}?{urlencode(params)}\n{note}'


def cpsc_recall_title(text: str) -> str | None:
    m=re.fullmatch(r'(cpsc recall id|رقم استدعاء منتج من الهيئة الأميركية)\s*:\s*([1-9][0-9]{3,6})',text.strip(),re.I)
    if not m:
        return None
    ar=m[1].startswith('رقم'); ident=m[2]
    url='https://www.saferproducts.gov/RestWebServices/Recall'
    try:
        rows=public_provider_http.get(url,{'format':'json','RecallID':ident})
        need(isinstance(rows,list) and 1<=len(rows)<=30 and all(isinstance(r,dict) for r in rows))
        selected=[r for r in rows if str(r.get('RecallID'))==ident]
        need(len(selected)==1)
        row=selected[0]
        title=clean(row.get('Title'),140)
        stamp=row.get('RecallDate'); ref=row.get('RecallNumber'); official_link=row.get('URL')
        need(bool(title) and isinstance(stamp,str) and bool(re.match(r'^[0-9]{4}-[0-9]{2}-[0-9]{2}T',stamp)) and isinstance(ref,str) and bool(re.fullmatch(r'[0-9]{4,9}',ref)))
        day=date.fromisoformat(stamp[:10])
        need(isinstance(official_link,str) and len(official_link)<=250)
        parsed=urlsplit(official_link)
        need(parsed.scheme=='https' and parsed.netloc=='www.cpsc.gov' and bool(re.fullmatch(r'/Recalls/[0-9]{4}/[A-Za-z0-9_-]+',parsed.path)) and not parsed.fragment and not parsed.query)
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من إشعار الاستدعاء بهالرقم.', 'That exact CPSC recall notice could not be verified.')
    note='قارن رقم الموديل مع الإشعار الرسمي لتعرف إذا بيشمله الاستدعاء.' if ar else 'Check the official notice for affected model numbers; this does not determine whether your item is included.'
    return f'{title} ({day}; CPSC {ref})\n{official_link}\n{note}'


def smithsonian_nsf_education_award(text: str) -> str | None:
    if not re.fullmatch(r'(nsf museum education award|منحة تعليم المتحف من مؤسسة العلوم)[؟?]?',text.strip(),re.I):
        return None
    ar='المتحف' in text
    source='https://api.nsf.gov/services/v1/awards/2005404.json'
    try:
        row=public_provider_http.get(source,{})
        awards=row['response']['award']
        need(isinstance(awards,list) and len(awards)==1 and isinstance(awards[0],dict))
        award=awards[0]
        need(award.get('id')=='2005404' and award.get('agency')=='NSF' and award.get('dirAbbr')=='EDU' and award.get('awardeeName')=='Smithsonian Institution')
        title=clean(award.get('title'),155);stamp=award.get('date')
        need(bool(title) and isinstance(stamp,str) and bool(re.fullmatch(r'[0-9]{2}/[0-9]{2}/[0-9]{4}',stamp)))
        day=datetime.strptime(stamp,'%m/%d/%Y').date()
    except (ValueError,TypeError,KeyError):
        return fail(ar,'ما قدرت أتأكد من منحة تعليم المتحف من سجل مؤسسة العلوم.', 'The Smithsonian museum-education award record could not be verified.')
    note='عنوان وتاريخ منحة تعليمية محددة، مو طلب تمويل.' if ar else 'Public record of the specific educational award, not a funding offer.'
    return f'{title} (NSF 2005404, {day})\n{source}\n{note}'


ROUTES=(
    ('energy-star-fridge',energy_star_fridge,'ENERGY STAR product catalog'),
    ('cpsc-recall-id',cpsc_recall_title,'U.S. CPSC recall catalog'),
    ('nsf-museum-education-award',smithsonian_nsf_education_award,'NSF education award catalog'),
)
