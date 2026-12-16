"""New public references with an explicit city and exact UN goal identity."""
from __future__ import annotations

import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

from app import public_provider_http
from app.catalog_common import clean, fail, need, price


def ipma_lisbon_forecast(text: str) -> str | None:
    if not re.fullmatch(r'(ipma lisbon forecast|نشرة طقس لشبونة البرتغالية)[؟?]?',text.strip(),re.I):
        return None
    ar='لشبونة' in text
    zone=ZoneInfo('Europe/Lisbon')
    today=datetime.now(zone).date()
    url='https://api.ipma.pt/open-data/forecast/meteorology/cities/daily/1110600.json'
    try:
        row=public_provider_http.get(url,{})
        need(isinstance(row,dict) and row.get('owner')=='IPMA' and row.get('country')=='PT' and row.get('globalIdLocal')==1110600)
        raw=row.get('dataUpdate')
        need(isinstance(raw,str) and bool(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}',raw)))
        issued=datetime.fromisoformat(raw).replace(tzinfo=ZoneInfo('UTC'))
        need(-60<=(datetime.now(ZoneInfo('UTC'))-issued).total_seconds()<=36*3600)
        data=row.get('data')
        need(isinstance(data,list) and 1<=len(data)<=10 and all(isinstance(x,dict) for x in data))
        matching=[x for x in data if x.get('forecastDate')==today.isoformat()]
        need(len(matching)==1)
        forecast=matching[0]
        low,high,rain=(forecast.get(k) for k in ('tMin','tMax','precipitaProb'))
        need(all(isinstance(v,str) and bool(re.fullmatch(r'-?[0-9]{1,3}(?:[.][0-9]{1,2})?',v)) for v in (low,high,rain)))
        low,high,rain=map(float,(low,high,rain))
        need(-30<=low<=high<=55 and 0<=rain<=100)
    except (ValueError,TypeError,OverflowError):
        return fail(ar,'ما قدرت أتأكد من توقعات لشبونة لليوم من هيئة الأرصاد البرتغالية.', 'The Lisbon forecast for today could not be verified from IPMA.')
    title='توقّع لشبونة' if ar else 'Lisbon forecast'
    probability='احتمال هطول' if ar else 'precipitation probability'
    note='توقّع يومي، مو إنذار مباشر.' if ar else 'Daily forecast, not a live alert.'
    return f'{title} ({today}): {low:g}–{high:g} °C, {probability} {rain:g}%.\n{url}\n{note}'


def un_sdg_goal(text: str) -> str | None:
    m=re.fullmatch(r'(un sdg|هدف تنمية أممي)\s*:\s*([1-9]|1[0-7])',text.strip(),re.I)
    if not m:
        return None
    ar=m[1].startswith('هدف'); goal=m[2]
    source='https://unstats.un.org/SDGAPI/v1/sdg/Goal/List'
    try:
        rows=public_provider_http.get(source,{})
        need(isinstance(rows,list) and len(rows)==17 and all(isinstance(x,dict) for x in rows))
        matches=[row for row in rows if row.get('code')==goal and row.get('uri')==f'/v1/sdg/Goal/{goal}']
        need(len(matches)==1)
        title=clean(matches[0].get('title'),160)
        need(bool(title))
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من عنوان هالهدف بسجل الأمم المتحدة.', 'That goal title could not be verified in the UN catalog.')
    lead='هدف التنمية المستدامة' if ar else 'UN Sustainable Development Goal'
    return f'{lead} {goal}: {title}\n{source}'



def bis_us_policy_midpoint(text: str) -> str | None:
    if not re.fullmatch(r'(bis us policy midpoint|الفائدة الأميركية المرجعية من بنك التسويات)[؟?]?',text.strip(),re.I):
        return None
    ar='الأميركية' in text
    source='https://stats.bis.org/api/v1/data/BIS,WS_CBPOL,1.0/D.US'
    try:
        row=public_provider_http.get(source,{'lastNObservations':1,'format':'sdmx-json'})
        data=row['data']; dimensions=data['structure']['dimensions']; series=dimensions['series']
        need(isinstance(series,list) and [(d['id'],[v['id'] for v in d['values']]) for d in series]==[('FREQ',['D']),('REF_AREA',['US'])])
        times=dimensions['observation']
        need(isinstance(times,list) and len(times)==1 and times[0]['id']=='TIME_PERIOD' and len(times[0]['values'])==1)
        raw=times[0]['values'][0]['id']
        need(isinstance(raw,str) and bool(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',raw)))
        dated=date.fromisoformat(raw)
        need(0<=(datetime.now(ZoneInfo('America/New_York')).date()-dated).days<=45 and dated.year>=1986)
        attributes=data['structure']['attributes']
        units=[a for a in attributes['dataset'] if a['id']=='UNIT_MEASURE']
        method=[a for a in attributes['series'] if a['id']=='COMPILATION']
        need(len(units)==1 and [v['id'] for v in units[0]['values']]==['368'] and len(method)==1 and len(method[0]['values'])==1)
        explanation=method[0]['values'][0]['id']
        need(isinstance(explanation,str) and 'mid-point of the Federal Reserve target rate' in explanation)
        sets=data['dataSets']
        need(isinstance(sets,list) and len(sets)==1 and set(sets[0]['series'])=={'0:0'})
        points=sets[0]['series']['0:0']['observations']
        need(set(points)=={'0'} and isinstance(points['0'],list) and bool(points['0']))
        rate=price(points['0'][0],0,40)
    except (ValueError,TypeError,KeyError,IndexError,AttributeError):
        return fail(ar,'ما قدرت أتأكد من القيمة المرجعية المنشورة بسجل BIS.', 'The published BIS reference series could not be verified.')
    title='منتصف نطاق الفائدة الأميركية حسب سجل BIS' if ar else 'U.S. policy target midpoint as published in the BIS series'
    note='قيمة مؤرّخة بالسجل، مو سعر قرض أو عرض شراء.' if ar else 'Dated reference observation, not a loan or a transaction quote.'
    return f'{title}: {rate}% ({dated}).\n{source}?lastNObservations=1&format=sdmx-json\n{note}'


ROUTES=(
    ('ipma-lisbon-forecast',ipma_lisbon_forecast,'Portuguese Institute for Sea and Atmosphere'),
    ('un-sdg-goal',un_sdg_goal,'UN Statistics Division SDG API'),
    ('bis-us-policy-midpoint',bis_us_policy_midpoint,'Bank for International Settlements'),
)
