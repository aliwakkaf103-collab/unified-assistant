"""New catalog and dated rates sources, without account or download actions."""
from __future__ import annotations

import csv
import io
import re
from datetime import date,datetime
from zoneinfo import ZoneInfo

from app import public_provider_http
from app.catalog_common import clean,fail,need,price


def rba_aud_usd(text: str) -> str | None:
    if not re.fullmatch(r'(rba aud usd|سعر الدولار الأسترالي من بنك الاحتياط)[؟?]?',text.strip(),re.I):
        return None
    ar='الأسترالي' in text
    url='https://www.rba.gov.au/statistics/tables/csv/f11.1-data.csv'
    try:
        raw=public_provider_http.get(url,{},text=True)
        need(isinstance(raw,str) and len(raw)<=256000)
        rows=[x for x in csv.reader(io.StringIO(raw.lstrip('\ufeff')),strict=True) if x and x[0].strip()]
        need(10<=len(rows)<=2800 and rows[0][0].startswith('F11.1'))
        ids=[i for i,x in enumerate(rows) if x[0]=='Series ID']
        need(len(ids)==1)
        index=ids[0]
        need(rows[index].count('FXRUSD')==1)
        col=rows[index].index('FXRUSD')
        headers={x[0]:x for x in rows[:index] if x[0] in {'Title','Units','Frequency','Type'}}
        need(all(len(headers.get(k,[]))>col and headers[k][col]==v for k,v in {'Title':'A$1=USD','Units':'USD','Frequency':'Daily','Type':'Indicative'}.items()))
        readings={}
        for row in rows[index+1:]:
            if not re.fullmatch(r'[0-9]{2}-[A-Z][a-z]{2}-[0-9]{4}',row[0]) or len(row)<=col or not re.fullmatch(r'[0-9][.][0-9]{3,6}',row[col]):
                continue
            dated=datetime.strptime(row[0],'%d-%b-%Y').date()
            value=price(row[col],0.1,3)
            need(dated not in readings or readings[dated]==value)
            readings[dated]=value
        need(bool(readings))
        day=max(readings)
        need(0<=(datetime.now(ZoneInfo('Australia/Sydney')).date()-day).days<=10)
    except (ValueError,TypeError,IndexError,csv.Error):
        return fail(ar,'ما قدرت أتأكد من سعر مرجعي حديث بجدول بنك الاحتياط الأسترالي.', 'A recent reference value in the RBA table could not be verified.')
    note='سعر إرشادي مؤرّخ من جدول بنك الاحتياط، مو سعر شراء أو بيع.' if ar else 'Dated indicative value from the RBA table, not a buy or sell quote.'
    return f'1 AUD = {readings[day]} USD ({day}).\n{url}\n{note}'


def crates_release(text: str) -> str | None:
    m=re.fullmatch(r'(crates release|إصدار حزمة رست)\s*:\s*([a-z][a-z0-9_-]{1,39}) ([0-9]{1,4}[.][0-9]{1,4}[.][0-9]{1,4})',text.strip(),re.I)
    if not m:
        return None
    ar=m[1].startswith('إصدار'); crate,version=m[2].lower(),m[3]
    root=f'https://crates.io/api/v1/crates/{crate}/{version}'
    try:
        row=public_provider_http.get(root,{})
        item=row['version']
        need(item.get('crate')==crate and item.get('num')==version and type(item.get('yanked')) is bool)
        license_tag=item.get('license')
        need(isinstance(license_tag,str) and bool(re.fullmatch(r'[A-Za-z0-9(). +\-/]{1,90}',license_tag)))
    except (ValueError,TypeError,AttributeError,KeyError):
        return fail(ar,'ما قدرت أتأكد من هالإصدار على سجل رست.', 'That exact Rust package release could not be verified.')
    state=('مسحوب من الاختيار' if item['yanked'] else 'مو مسحوب') if ar else ('yanked' if item['yanked'] else 'not flagged as yanked')
    return f'{crate} {version}: {license_tag}; {state}.\n{root}'


def deezer_album(text: str) -> str | None:
    m=re.fullmatch(r'(deezer album|ألبوم ديزر)\s*:\s*([1-9][0-9]{2,11})',text.strip(),re.I)
    if not m:
        return None
    ar=m[1].startswith('ألبوم'); ident=m[2]
    source='https://api.deezer.com/album/'+ident
    try:
        row=public_provider_http.get(source,{})
        need(isinstance(row,dict) and str(row.get('id'))==ident and row.get('type')=='album')
        label=clean(row.get('title'),110); raw=row.get('release_date')
        need(bool(label) and isinstance(raw,str) and bool(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',raw)))
        day=date.fromisoformat(raw)
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من هالألبوم بفهرس ديزر.', 'That album could not be verified in the Deezer catalog.')
    note='من الفهرس، مو تأكيد إن الألبوم متاح للتشغيل عندك.' if ar else 'Catalog metadata, not a guarantee of playback availability.'
    return f'{label} ({day})\n{source}\n{note}'


ROUTES=(
    ('rba-aud-usd',rba_aud_usd,'Reserve Bank of Australia'),
    ('crates-release',crates_release,'crates.io'),
    ('deezer-album',deezer_album,'Deezer public catalog'),
)
