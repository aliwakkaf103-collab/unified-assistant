"""New environmental and public infrastructure reference metadata."""
from __future__ import annotations

import csv
import io
import re
from math import isfinite
from datetime import datetime,timezone

from app import public_provider_http
from app.catalog_common import clean,fail,need,price


def mauna_loa_monthly_co2(text: str) -> str | None:
    if not re.fullmatch(r'(mauna loa monthly co2|متوسط ثاني أكسيد الكربون الشهري بمونا لوا)[؟?]?',text.strip(),re.I):
        return None
    ar='مونا' in text
    source='https://gml.noaa.gov/webdata/ccgg/trends/co2/co2_mm_mlo.csv'
    try:
        raw=public_provider_http.get(source,{},text=True)
        need(isinstance(raw,str) and len(raw)<=256000)
        rows=list(csv.DictReader(io.StringIO('\n'.join(line for line in raw.lstrip('\ufeff').splitlines() if line.strip() and not line.startswith('#'))),strict=True))
        need(1<=len(rows)<=1300 and {'year','month','average','ndays','sdev','unc'} <= rows[0].keys())
        values={}
        for row in rows:
            if not re.fullmatch(r'[0-9]{4}',row.get('year','')) or not re.fullmatch(r'[0-9]{1,2}',row.get('month','')):
                continue
            y,m=int(row['year']),int(row['month'])
            need(1900<=y<=2100 and 1<=m<=12 and (y,m) not in values)
            values[y,m]=row
        need(bool(values))
        y,m=max(values)
        now=datetime.now(timezone.utc)
        need(1<=12*(now.year-y)+now.month-m<=6)
        row=values[y,m]
        mean=price(row['average'],250,700)
        uncertainties=(float(row['sdev']),float(row['unc']))
        need(1<=int(row['ndays'])<=31 and all(isfinite(v) and v>=0 for v in uncertainties))
    except (ValueError,TypeError,KeyError,OverflowError,csv.Error):
        return fail(ar,'ما قدرت أتأكد من آخر متوسط شهري منشور بسلسلة مونا لوا.', 'The latest monthly value in the Mauna Loa series could not be verified.')
    heading='متوسط ثاني أكسيد الكربون بسلسلة مونا لوا' if ar else 'Mauna Loa monthly atmospheric carbon dioxide series'
    note='متوسط شهري من NOAA، مو قراءة مباشرة أو متوسط عالمي.' if ar else 'NOAA monthly mean, not a real-time reading or global mean.'
    return f'{heading} ({y:04d}-{m:02d}): {mean} ppm\nhttps://gml.noaa.gov/ccgg/trends/data.html\n{note}'


def swiss_bln_layer(text: str) -> str | None:
    if not re.fullmatch(r'(swiss bln layer|فهرس المناظر الطبيعية السويسري)[؟?]?',text.strip(),re.I):
        return None
    ar='السويسري' in text
    src='https://api3.geo.admin.ch/rest/services/ech/MapServer/ch.bafu.bundesinventare-bln'
    try:
        row=public_provider_http.get(src,{})
        need(isinstance(row,dict) and row.get('id')=='ch.bafu.bundesinventare-bln' and row.get('name')=='BLN')
        fields=row.get('fields')
        need(isinstance(fields,list) and 2<=len(fields)<=40 and all(isinstance(f,dict) for f in fields))
        settings={f.get('name'):f.get('type') for f in fields}
        need(len(settings)==len(fields) and settings.get('bln_obj')=='INTEGER' and settings.get('bln_name')=='VARCHAR')
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من سجل طبقة BLN الرسمية.', 'The official Swiss BLN map layer metadata could not be verified.')
    label='سجل سويسري للمناظر والمعالم الطبيعية ذات الأهمية الوطنية' if ar else 'Swiss federal inventory of landscapes and natural monuments of national importance (BLN)'
    return f'{label}\nhttps://map.geo.admin.ch/?layers=ch.bafu.bundesinventare-bln'


def who_basic_water_indicator(text: str) -> str | None:
    if not re.fullmatch(r'(who basic drinking water indicator|مؤشر مياه الشرب الأساسية من منظمة الصحة)[؟?]?',text.strip(),re.I):
        return None
    ar='مياه' in text
    src='https://ghoapi.azureedge.net/api/Indicator(%27WSH_WATER_BASIC%27)'
    try:
        row=public_provider_http.get(src,{})
        need(isinstance(row,dict) and row.get('IndicatorCode')=='WSH_WATER_BASIC' and row.get('Language')=='EN')
        title=clean(row.get('IndicatorName'),120)
        need(title=='Population using at least basic drinking-water services (%)')
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من تعريف مؤشر مياه الشرب الأساسي.', 'The WHO basic drinking-water indicator title could not be verified.')
    description='اسم المؤشر بس، مو نسبة لبلد ولا تقييم لسلامة مي الشرب.' if ar else 'Indicator title only, not a national percentage or local water-safety assessment.'
    return f'{title} (WSH_WATER_BASIC)\n{src}\n{description}'


ROUTES=(
    ('noaa-mauna-loa-co2',mauna_loa_monthly_co2,'NOAA Global Monitoring Laboratory'),
    ('swiss-bln-layer',swiss_bln_layer,'Swiss federal geodata'),
    ('who-basic-water-indicator',who_basic_water_indicator,'WHO Global Health Observatory metadata'),
)
