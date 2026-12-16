"""Historical public references: fixed destinations and validated display fields."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app import public_provider_http
from app.catalog_common import clean, fail, need, num


_UUID = r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}'


def iss_position(text: str) -> str | None:
    if not re.fullmatch(r'(iss position|وين محطة الفضاء الدولية)[؟?]?', text.strip(), re.I):
        return None
    ar = 'محطة' in text
    try:
        row = public_provider_http.get('https://api.wheretheiss.at/v1/satellites/25544', {})
        need(isinstance(row, dict) and row.get('id') == 25544 and row.get('name') == 'iss' and row.get('units') == 'kilometers')
        stamp = row.get('timestamp')
        need(type(stamp) is int and -30 <= datetime.now(timezone.utc).timestamp() - stamp <= 300)
        point = [num(row.get(key), lo, hi) for key,lo,hi in [('latitude',-90,90),('longitude',-180,180),('altitude',200,600)]]
        observed = datetime.fromtimestamp(stamp, timezone.utc).isoformat(timespec='seconds')
    except (ValueError, TypeError, OverflowError):
        return fail(ar, 'ما قدرت أتأكد من رصد حديث لمحطة الفضاء.', 'A recent ISS position could not be verified.')
    lat, lon, alt = point
    lead = 'موقع محطة الفضاء الدولية التقريبي' if ar else 'Approximate ISS position'
    return f'{lead} ({observed}): {lat:.2f}°, {lon:.2f}°, {alt:.0f} km\nhttps://wheretheiss.at/'


def espn_scoreboard(text: str) -> str | None:
    if not re.fullmatch(r'(premier league today|مباريات الدوري الإنكليزي|مباريات الدوري الانكليزي)[؟?]?',text.strip(),re.I):
        return None
    ar = 'الدوري' in text
    zone = ZoneInfo('Europe/London')
    day = datetime.now(zone).date()
    try:
        row = public_provider_http.get('https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard', {'dates':day.strftime('%Y%m%d')})
        need(isinstance(row, dict) and isinstance(row.get('leagues'), list) and len(row['leagues'])==1)
        league = row['leagues'][0]
        need(isinstance(league,dict) and league.get('slug')=='eng.1')
        events = row.get('events')
        need(isinstance(events,list) and len(events)<=20)
        entries = []
        for event in events:
            need(isinstance(event,dict) and isinstance(event.get('date'),str))
            scheduled = datetime.fromisoformat(event['date'].replace('Z','+00:00'))
            need(scheduled.tzinfo is not None and scheduled.astimezone(zone).date()==day)
            label = clean(event.get('name'),100)
            need(bool(label))
            entries.append(f'{scheduled.astimezone(zone):%H:%M} {label}')
    except (ValueError, TypeError, OverflowError):
        return fail(ar, 'ما قدرت أتأكد من لوحة الدوري لهاليوم.', 'The Premier League board for that date could not be verified.')
    heading = f'الدوري الإنكليزي، {day} (توقيت لندن)' if ar else f'Premier League, {day} (London time)'
    summary = '\n'.join(entries) or ('لوحة ESPN ما عرضت مباريات لهاليوم.' if ar else 'ESPN lists no fixtures on this date.')
    return f'{heading}\n{summary}\nhttps://www.espn.com/soccer/league/_/name/eng.1'


def openfda_label(text: str) -> str | None:
    m = re.fullmatch(r'(fda label|ملصق دواء أمريكي)\s*:\s*([a-z][a-z0-9 -]{2,40})',text.strip(),re.I)
    if not m:
        return None
    ar,name = m[1].startswith('ملصق'),m[2].strip()
    try:
        row = public_provider_http.get('https://api.fda.gov/drug/label.json', {'search':f'openfda.generic_name:"{name}"','limit':1})
        need(isinstance(row,dict) and isinstance(row.get('results'),list) and len(row['results'])==1 and isinstance(row['results'][0],dict))
        result=row['results'][0]
        tags=result.get('openfda')
        need(isinstance(tags,dict) and isinstance(tags.get('generic_name'),list) and any(isinstance(x,str) and x.casefold()==name.casefold() for x in tags['generic_name']))
        ident=result.get('set_id'); effective=result.get('effective_time')
        need(isinstance(ident,str) and bool(re.fullmatch(_UUID,ident)) and isinstance(effective,str) and bool(re.fullmatch(r'[0-9]{8}',effective)))
        dated=datetime.strptime(effective,'%Y%m%d').date()
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من فهرس ملصقات هالاسم.','A matching openFDA label record could not be verified.')
    note='معرّف وتاريخ سجل مطابق، مو توصية طبية أو تأكيد إن المنتج الأنسب.' if ar else 'One matching label record, not medical advice or a product recommendation.'
    return f'{name}: {ident} ({dated})\nhttps://open.fda.gov/apis/drug/label/\n{note}'


def dailymed_label(text: str) -> str | None:
    m=re.fullmatch(r'(dailymed|نشرة دواء)\s*:\s*([a-z][a-z0-9 -]{2,40})',text.strip(),re.I)
    if not m:
        return None
    ar,name=m[1].startswith('نشرة'),m[2].strip()
    try:
        row=public_provider_http.get('https://dailymed.nlm.nih.gov/dailymed/services/v2/spls.json',{'drug_name':name,'pagesize':2})
        need(isinstance(row,dict) and isinstance(row.get('data'),list) and 1<=len(row['data'])<=2)
        pattern=re.compile(r'(?<![A-Za-z0-9])'+re.escape(name)+r'(?![A-Za-z0-9])', re.I)
        links=[]
        for item in row['data']:
            need(isinstance(item,dict))
            ident = item.get('setid')
            title=clean(item.get('title'),140)
            if pattern.search(title) and isinstance(ident,str) and re.fullmatch(_UUID,ident):
                links.append(f'{title}\nhttps://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={ident}')
        need(bool(links))
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من عناوين النشرات المطابقة.','No matching DailyMed label titles could be verified.')
    note='نتائج فهرس فقط، مو توصية علاجية أو اختيار منتج.' if ar else 'Index results only, not treatment advice or a product choice.'
    return '\n'.join(links)+'\n'+note


def cbr_rates(text: str) -> str | None:
    if not re.fullmatch(r'(cbr rates|سعر الدولار روسيا)[؟?]?',text.strip(),re.I):
        return None
    ar='سعر' in text
    try:
        row=public_provider_http.get('https://www.cbr-xml-daily.ru/daily_json.js',{})
        need(isinstance(row,dict) and isinstance(row.get('Valute'),dict))
        usd=row['Valute'].get('USD')
        need(isinstance(usd,dict) and usd.get('CharCode')=='USD' and type(usd.get('Nominal')) is int and usd['Nominal']==1)
        amount=num(usd.get('Value'),1,1000)
        stamp=row.get('Date')
        need(isinstance(stamp,str) and len(stamp)==25)
        published=datetime.fromisoformat(stamp)
        need(published.tzinfo is not None and -1 <= (datetime.now(ZoneInfo('Europe/Moscow')).date()-published.date()).days <= 7)
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من سعر مرجعي حديث من النسخة المرآة.','A recent reference rate could not be verified from the mirror.')
    note='من النسخة المرآة لبيانات البنك المركزي، مو سعر شراء أو بيع.' if ar else 'From the CBR data mirror, not a buy or sell rate.'
    return f'1 USD = {amount:.4f} RUB ({published.date()})\nhttps://www.cbr-xml-daily.ru/\n{note}'


ROUTES=(
    ('iss-position',iss_position,'Where the ISS at?'),
    ('espn-scoreboard',espn_scoreboard,'ESPN'),
    ('openfda-label',openfda_label,'openFDA'),
    ('dailymed-label',dailymed_label,'DailyMed'),
    ('cbr-rates',cbr_rates,'CBR data mirror'),
)
