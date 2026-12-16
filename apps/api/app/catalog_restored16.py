"""Historical public records with deliberately limited output fields."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from app import public_provider_http
from app.catalog_common import clean, fail, need


def asteroid_approaches(text: str) -> str | None:
    if not re.fullmatch(r'(asteroid approaches|اقترابات الكويكبات)[؟?]?',text.strip(),re.I):
        return None
    ar='الكويكبات' in text
    now=datetime.now(timezone.utc)
    end=now+timedelta(days=7)
    params={'dist-max':'0.05','date-min':str(now.date()),'date-max':str(end.date()+timedelta(days=1)),'sort':'date','fullname':'true'}
    try:
        row=public_provider_http.get('https://ssd-api.jpl.nasa.gov/cad.api',params)
        need(isinstance(row,dict))
        count=row.get('count')
        need(type(count) is int and 0<=count<=400)
        data=row.get('data',[])
        need(isinstance(data,list) and count==len(data))
        candidates=[]
        if data:
            fields=row.get('fields')
            need(isinstance(fields,list) and len(fields)==len(set(fields)) and {'des','cd','dist'} <= set(fields))
            i_name,i_when,i_dist=(fields.index(k) for k in ('des','cd','dist'))
            for record in data:
                need(isinstance(record,list) and len(record)==len(fields))
                name=clean(record[i_name],35)
                when=record[i_when];raw_dist=record[i_dist]
                need(bool(name) and isinstance(when,str) and len(when)==17 and isinstance(raw_dist,str) and bool(re.fullmatch(r'[0-9.]{1,24}(?:[Ee][+-]?[0-9]{1,2})?',raw_dist)))
                timestamp=datetime.strptime(when,'%Y-%b-%d %H:%M').replace(tzinfo=timezone.utc)
                distance=Decimal(raw_dist)
                need(Decimal(0)<distance<=Decimal('0.05'))
                if now <= timestamp <= end:
                    candidates.append((timestamp,name,distance))
    except (ValueError,TypeError,IndexError,InvalidOperation):
        return fail(ar,'ما قدرت أتأكد من سجل اقتراب الكويكبات.','The asteroid close-approach record could not be verified.')
    if candidates:
        timestamp,name,distance=min(candidates)
        heading='الاقتراب المسجّل التالي' if ar else 'Next listed approach'
        line=f'{heading}: {name}, {timestamp:%Y-%m-%d %H:%M} UTC, {distance:.6f} AU.'
    else:
        line='ما في اقتراب مدرج ضمن 0.05 وحدة فلكية خلال سبعة أيام.' if ar else 'No listed approaches within 0.05 AU over the next seven days.'
    note='مسافة اقتراب متوقعة، مو تحذير اصطدام.' if ar else 'Predicted approach distance, not an impact alert.'
    return f'{line}\nhttps://cneos.jpl.nasa.gov/ca/\n{note}'


def iss_catalog_epoch(text: str) -> str | None:
    m=re.fullmatch(r'(satellite tle|عناصر مدار قمر)\s*:\s*(25544)',text.strip(),re.I)
    if not m:
        return None
    ar=m[1].startswith('عناصر')
    try:
        rows=public_provider_http.get('https://celestrak.org/NORAD/elements/gp.php',{'CATNR':'25544','FORMAT':'json'})
        need(isinstance(rows,list) and len(rows)==1 and isinstance(rows[0],dict))
        row=rows[0]
        need(row.get('NORAD_CAT_ID')==25544 and row.get('OBJECT_NAME')=='ISS (ZARYA)')
        stamp=row.get('EPOCH')
        need(isinstance(stamp,str) and bool(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[.][0-9]{1,6})?',stamp)))
        epoch=datetime.fromisoformat(stamp).replace(tzinfo=timezone.utc)
        need(-300 <= (datetime.now(timezone.utc)-epoch).total_seconds() <= 4*86400)
    except (ValueError,TypeError,OverflowError):
        return fail(ar,'ما قدرت أتأكد من تاريخ سجل محطة الفضاء.','The ISS catalog epoch could not be verified.')
    note='تاريخ سجل فقط، مو موقع لحظي أو عناصر مدار.' if ar else 'Catalog timestamp only, not a live position or orbital elements.'
    return f'ISS (NORAD 25544): {epoch.isoformat(timespec="seconds")}\nhttps://celestrak.org/NORAD/elements/\n{note}'


_TRIAL_STATES = frozenset({'NOT_YET_RECRUITING','RECRUITING','ENROLLING_BY_INVITATION','ACTIVE_NOT_RECRUITING','SUSPENDED','TERMINATED','COMPLETED','WITHDRAWN','UNKNOWN','AVAILABLE','NO_LONGER_AVAILABLE','TEMPORARILY_NOT_AVAILABLE','APPROVED_FOR_MARKETING','WITHHELD'})


def clinical_trial(text: str) -> str | None:
    m=re.fullmatch(r'(trial|تجربة سريرية)\s*:\s*(NCT[0-9]{8})',text.strip(),re.I)
    if not m:
        return None
    ar,nct=m[1].startswith('تجربة'),m[2].upper()
    try:
        row=public_provider_http.get(f'https://clinicaltrials.gov/api/v2/studies/{nct}',{'fields':'NCTId,BriefTitle,OverallStatus'})
        need(isinstance(row,dict) and isinstance(row.get('protocolSection'),dict))
        section=row['protocolSection']
        ident,status=section.get('identificationModule'),section.get('statusModule')
        need(isinstance(ident,dict) and ident.get('nctId')==nct and isinstance(status,dict))
        state=status.get('overallStatus')
        title=clean(ident.get('briefTitle'),150)
        need(bool(title) and isinstance(state,str) and state in _TRIAL_STATES)
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من سجل هالتجربة.', 'That registry entry could not be verified.')
    note='عنوان وحالة بالسجل فقط، مو تقييم للأهلية أو توصية علاجية.' if ar else 'Registry title and status only, not an eligibility or treatment recommendation.'
    return f'{title} ({nct}): {state.lower().replace("_"," ")}\nhttps://clinicaltrials.gov/study/{nct}\n{note}'


ROUTES=(
    ('nasa-asteroid-approaches',asteroid_approaches,'NASA/JPL CNEOS'),
    ('celestrak-tle',iss_catalog_epoch,'CelesTrak'),
    ('clinical-trial',clinical_trial,'ClinicalTrials.gov'),
)
