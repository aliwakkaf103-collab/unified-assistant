"""New public weather and library metadata from distinct publishers."""
from __future__ import annotations

import re
from datetime import datetime,timezone
from xml.etree import ElementTree

from app import public_provider_http
from app.catalog_common import clean,fail,need,num


def eccc_toronto_observation(text: str) -> str | None:
    if not re.fullmatch(r'(eccc toronto observation|رصد طقس تورونتو الكندي)[؟?]?',text.strip(),re.I):
        return None
    ar='تورونتو' in text
    source='https://api.weather.gc.ca/collections/citypageweather-realtime/items/on-143'
    try:
        row=public_provider_http.get(source,{})
        need(isinstance(row,dict) and row.get('type')=='Feature' and row.get('id')=='on-143')
        p=row['properties']
        need(p['name']['en']=='Toronto' and p['region']['en']=='City of Toronto')
        current=p['currentConditions']
        stamp=current['timestamp']['en']
        need(isinstance(stamp,str) and bool(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z',stamp)))
        observed=datetime.fromisoformat(stamp.replace('Z','+00:00'))
        need(-60 <= (datetime.now(timezone.utc)-observed).total_seconds() <= 3*3600)
        temperature=current['temperature']
        need(temperature['units']['en']=='C')
        degrees=num(temperature['value']['en'],-70,60)
        station=clean(current['station']['value']['en'],65)
        need(bool(station))
    except (ValueError,TypeError,KeyError,OverflowError):
        return fail(ar,'ما قدرت أتأكد من رصد حديث لتورونتو.', 'A recent Environment Canada observation for Toronto could not be verified.')
    label='آخر رصد منشور ضمن سجل تورونتو' if ar else 'Latest observation in the Toronto feed'
    note='رصد بمحطة محددة، مو توقّع.' if ar else 'Station observation, not a forecast.'
    return f'{label}: {degrees:.1f} °C, {observed:%Y-%m-%d %H:%M} UTC ({station}).\n{source}\n{note}'


_SRU='http://www.loc.gov/zing/srw/'
_DC='http://purl.org/dc/elements/1.1/'
_OAI='http://www.openarchives.org/OAI/2.0/oai_dc/'


def dnb_record(text: str) -> str | None:
    m=re.fullmatch(r'(dnb record|سجل المكتبة الألمانية)\s*:\s*([1-9][0-9]{6,10}[0-9X])',text.strip(),re.I)
    if not m:
        return None
    ar=m[1].startswith('سجل'); number=m[2].upper()
    try:
        answer=public_provider_http.get('https://services.dnb.de/sru/dnb',{'version':'1.1','operation':'searchRetrieve','query':'num='+number,'maximumRecords':1,'recordSchema':'oai_dc'},text=True)
        need(isinstance(answer,str) and len(answer)<=256000 and not re.search(r'<!\s*(?:doctype|entity)\b',answer,re.I))
        root=ElementTree.fromstring(answer)
        need(root.tag==f'{{{_SRU}}}searchRetrieveResponse' and root.findtext(f'{{{_SRU}}}numberOfRecords')=='1')
        path=f'{{{_SRU}}}records/{{{_SRU}}}record/{{{_SRU}}}recordData/{{{_OAI}}}dc'
        fields=root.findall(path)
        need(len(fields)==1 and number in [n.text for n in fields[0].findall(f'{{{_DC}}}identifier')])
        title=clean(fields[0].findtext(f'{{{_DC}}}title'),160)
        year=fields[0].findtext(f'{{{_DC}}}date') or ''
        need(bool(title))
    except (ValueError,TypeError,ElementTree.ParseError):
        return fail(ar,'ما قدرت أتأكد من رقم السجل بالمكتبة الوطنية الألمانية.','That German National Library record could not be verified.')
    when=f' ({year})' if re.fullmatch(r'[1-2][0-9]{3}',year) else ''
    label='سجل فهرس، مو تأكيد توافر النسخة.' if ar else 'Bibliographic record, not proof of availability.'
    return f'{title}{when}\nhttps://d-nb.info/{number}\n{label}'


ROUTES=(
    ('eccc-toronto-observation',eccc_toronto_observation,'Environment and Climate Change Canada'),
    ('dnb-record',dnb_record,'German National Library'),
)
