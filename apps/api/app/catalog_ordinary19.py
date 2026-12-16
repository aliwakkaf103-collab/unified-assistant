"""New keyless public references that do not use personal context."""
from __future__ import annotations

import re
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from app import public_provider_http
from app.catalog_common import clean, fail, need, price


def jma_tokyo_forecast(text: str) -> str | None:
    if not re.fullmatch(r'(jma tokyo forecast|نشرة طقس طوكيو اليابانية)[؟?]?',text.strip(),re.I):
        return None
    ar='طوكيو' in text
    source='https://www.jma.go.jp/bosai/forecast/data/overview_forecast/130000.json'
    try:
        result=public_provider_http.get(source,{})
        need(isinstance(result,dict) and result.get('targetArea')=='東京都' and result.get('publishingOffice')=='気象庁')
        stamp=result.get('reportDatetime')
        need(isinstance(stamp,str) and bool(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\+09:00',stamp)))
        issued=datetime.fromisoformat(stamp)
        need(-60 <= (datetime.now(timezone.utc)-issued).total_seconds() <= 18*3600)
        raw=result.get('text')
        need(isinstance(raw,str) and 1<=len(raw)<=1600)
        excerpt=clean(raw,300)
        need(bool(excerpt))
    except (ValueError,TypeError,OverflowError):
        return fail(ar,'ما قدرت أتأكد من نشرة حديثة لطوكيو من هيئة الأرصاد اليابانية.', 'A recent Tokyo JMA forecast could not be verified.')
    lead='مقتطف النشرة الرسمية لطوكيو (بالياباني)' if ar else 'Official Tokyo forecast excerpt (Japanese)'
    note='مقتطف من النشرة، مو خدمة إنذار مباشر.' if ar else 'Forecast excerpt, not a live alert service.'
    return f'{lead}, {issued:%Y-%m-%d %H:%M} JST:\n{excerpt}\n{source}\n{note}'


def norges_usd_nok(text: str) -> str | None:
    if not re.fullmatch(r'(norges bank usd nok|سعر الدولار بنك النرويج)[؟?]?',text.strip(),re.I):
        return None
    ar='النرويج' in text
    source='https://data.norges-bank.no/api/data/EXR/B.USD.NOK.SP'
    try:
        payload=public_provider_http.get(source,{'format':'sdmx-json','lastNObservations':1})
        need(isinstance(payload,dict) and isinstance(payload.get('data'),dict))
        data=payload['data']
        structure=data['structure']['dimensions']
        dims=structure['series']
        need(isinstance(dims,list) and len(dims)==4)
        for dim,key,expected in zip(dims,('FREQ','BASE_CUR','QUOTE_CUR','TENOR'),('B','USD','NOK','SP'),strict=True):
            need(dim['id']==key and [v['id'] for v in dim['values']]==[expected])
        observation=structure['observation']
        need(isinstance(observation,list) and len(observation)==1 and observation[0]['id']=='TIME_PERIOD')
        values=observation[0]['values']
        need(isinstance(values,list) and len(values)==1)
        stamp=values[0]['id']
        need(isinstance(stamp,str) and bool(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',stamp)))
        dated=date.fromisoformat(stamp)
        need(0<=(datetime.now(ZoneInfo('Europe/Oslo')).date()-dated).days<=10)
        sets=data['dataSets']
        need(isinstance(sets,list) and len(sets)==1 and set(sets[0]['series'])=={'0:0:0:0'})
        points=sets[0]['series']['0:0:0:0']['observations']
        need(set(points)=={'0'} and isinstance(points['0'],list) and bool(points['0']))
        quoted=price(points['0'][0],1,100)
    except (ValueError,TypeError,KeyError,IndexError,AttributeError):
        return fail(ar,'ما قدرت أتأكد من السعر المرجعي المنشور من بنك النرويج.', 'The Norges Bank reference rate could not be verified.')
    note='سعر مرجعي مؤرّخ، مو سعر بيع أو شراء.' if ar else 'Dated reference rate, not a buy or sell price.'
    return f'1 USD = {quoted} NOK ({dated})\n{source}?format=sdmx-json&lastNObservations=1\n{note}'


ROUTES=(
    ('jma-tokyo-forecast',jma_tokyo_forecast,'Japan Meteorological Agency'),
    ('norges-bank-usd-nok',norges_usd_nok,'Norges Bank'),
)
