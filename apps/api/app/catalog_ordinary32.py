"""Public environmental and historical asset references, with no user location."""
from __future__ import annotations

import re
from datetime import date
from urllib.parse import urlencode

from app import public_provider_http
from app.catalog_common import clean,fail,need,num


def era5_collection_metadata(text: str) -> str | None:
    if not re.fullmatch(r'(era5 catalog entry|سجل بيانات المناخ إيرا 5)[؟?]?',text.strip(),re.I):
        return None
    ar='المناخ' in text
    ident='reanalysis-era5-single-levels'
    src='https://cds.climate.copernicus.eu/api/catalogue/v1/collections/'+ident
    try:
        row=public_provider_http.get(src,{})
        need(isinstance(row,dict) and row.get('type')=='Collection' and row.get('id')==ident)
        title=clean(row.get('title'),135)
        need(title.startswith('ERA5 hourly data on single levels'))
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من سجل مجموعة ERA5.', 'The ERA5 collection metadata could not be verified.')
    note='اسم ووصف فهرسي فقط، مو قياس أو توقع أو تنزيل بيانات.' if ar else 'Catalog title only, not an observation, forecast, or dataset download.'
    return f'{title} ({ident})\n{src}\n{note}'


def fuji_elevation_grid(text: str) -> str | None:
    if not re.fullmatch(r'(fuji elevation grid|تقدير شبكة ارتفاع جبل فوجي)[؟?]?',text.strip(),re.I):
        return None
    ar='فوجي' in text
    src='https://api.opentopodata.org/v1/srtm90m'
    lat,lng=35.3606,138.7274
    params={'locations':f'{lat},{lng}'}
    try:
        row=public_provider_http.get(src,params)
        need(isinstance(row,dict) and row.get('status')=='OK' and isinstance(row.get('results'),list) and len(row['results'])==1 and isinstance(row['results'][0],dict))
        item=row['results'][0]
        need(item.get('dataset')=='srtm90m' and item.get('location')=={'lat':lat,'lng':lng})
        estimate=num(item.get('elevation'),1000,4500)
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من نقطة الارتفاع المرجعية العامة بفوجي.', 'The public Fuji terrain-grid reference point could not be verified.')
    label='تقدير شبكة الارتفاع عند نقطة عامة على فوجي' if ar else 'Terrain-grid estimate at a fixed public Mount Fuji point'
    note='تقدير من شبكة SRTM بدقة تقريبية 90 متر، مو ارتفاع القمة المقاس أو للملاحة.' if ar else 'Approximate SRTM 90 m grid estimate, not the surveyed summit height or a navigation reading.'
    return f'{label}: {estimate:.0f} m\n{src}?{urlencode(params)}\n{note}'


def fema_harvey_archive(text: str) -> str | None:
    if not re.fullmatch(r'(fema harvey archived declaration|إعلان في ما عن إعصار هارفي)[؟?]?',text.strip(),re.I):
        return None
    ar='هارفي' in text
    source='https://www.fema.gov/api/open/v2/DisasterDeclarationsSummaries'
    params={'$filter':"disasterNumber eq 4332 and state eq 'TX'",'$select':'disasterNumber,state,declarationDate,declarationTitle','$top':3}
    try:
        row=public_provider_http.get(source,params)
        need(isinstance(row,dict) and isinstance(row.get('DisasterDeclarationsSummaries'),list))
        records=row['DisasterDeclarationsSummaries']
        need(1<=len(records)<=3)
        summary=set()
        for item in records:
            need(isinstance(item,dict) and item.get('disasterNumber')==4332 and item.get('state')=='TX' and item.get('declarationTitle')=='HURRICANE HARVEY')
            stamp=item.get('declarationDate')
            need(isinstance(stamp,str) and bool(re.match(r'^2017-[0-9]{2}-[0-9]{2}T',stamp)))
            day=date.fromisoformat(stamp[:10]);summary.add(day)
        need(len(summary)==1)
        (day,)=summary
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من سجل إعلان هارفي التاريخي بتكساس.', 'The historic Texas Harvey declaration could not be verified in the FEMA archive.')
    note='إعلان مؤرّخ بالأرشيف، مو حالة طوارئ راهنة أو أهلية للمساعدة.' if ar else 'Archived declaration, not a current emergency or assistance eligibility determination.'
    return f'Hurricane Harvey, Texas (FEMA 4332): {day}\n{source}?{urlencode(params)}\n{note}'


ROUTES=(
    ('era5-catalog-entry',era5_collection_metadata,'Copernicus Climate Data Store catalog'),
    ('fuji-elevation-grid',fuji_elevation_grid,'Open Topo Data fixed Fuji example'),
    ('fema-harvey-archive',fema_harvey_archive,'OpenFEMA declaration archive'),
)
