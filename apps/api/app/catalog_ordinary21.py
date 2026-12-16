"""New Canadian legislative and NOAA space-weather references."""
from __future__ import annotations

import re
from datetime import datetime,timezone
from xml.etree import ElementTree

from app import public_provider_http
from app.catalog_common import clean,fail,need,num


def canada_bill_metadata(text: str) -> str | None:
    m=re.fullmatch(r'(canada bill metadata|بيانات مشروع قانون كندي)\s*:\s*([1-9][0-9])-([1-9])\s+([cs])-([1-9][0-9]{0,3})',text.strip(),re.I)
    if not m:
        return None
    ar='كندي' in m[1]; parliament,session,house,sequence=m[2],m[3],m[4].upper(),m[5]
    number=f'{house}-{sequence}'
    target=f'https://www.parl.ca/legisinfo/en/bill/{parliament}-{session}/{number.lower()}'
    try:
        raw=public_provider_http.get(target+'/xml',{},text=True)
        need(isinstance(raw,str) and len(raw)<=256000 and not re.search(r'<!\s*(?:doctype|entity)\b',raw,re.I))
        root=ElementTree.fromstring(raw)
        bills=root.findall('Bill')
        need(root.tag=='Bills' and len(bills)==1)
        bill=bills[0]
        need(bill.findtext('NumberCode')==number and bill.findtext('ParliamentNumber')==parliament and bill.findtext('SessionNumber')==session)
        title=clean(bill.findtext('LongTitleEn'),155)
        stage=clean(bill.findtext('StatusNameEn'),75)
        need(bool(title) and bool(stage))
    except (ValueError,TypeError,ElementTree.ParseError):
        return fail(ar,'ما قدرت أتأكد من سجل مشروع القانون بهالجلسة.', 'That bill record could not be verified for the selected session.')
    note='مرحلة المشروع حسب السجل، مو تحديد إن كل الأحكام نافذة.' if ar else 'Status as recorded by Parliament, not proof that all provisions are in force.'
    return f'{title} ({number}, {parliament}-{session}): {stage}\n{target}\n{note}'


def noaa_kp_observation(text: str) -> str | None:
    if not re.fullmatch(r'(noaa kp|مؤشر النشاط المغناطيسي)[؟?]?',text.strip(),re.I):
        return None
    ar='مؤشر' in text
    source='https://services.swpc.noaa.gov/json/planetary_k_index_1m.json'
    try:
        rows=public_provider_http.get(source,{})
        need(isinstance(rows,list) and 1<=len(rows)<=700)
        records=[]
        for row in rows:
            need(isinstance(row,dict))
            stamp=row.get('time_tag')
            need(isinstance(stamp,str) and bool(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}',stamp)))
            when=datetime.fromisoformat(stamp).replace(tzinfo=timezone.utc)
            score=num(row.get('estimated_kp'),0,9)
            records.append((when,score))
        # NOAA's live estimate feed may include more than one data point per interval.
        latest=max(when for when,_ in records)
        last_scores={score for when,score in records if when==latest}
        need(len(last_scores)==1 and -60<=(datetime.now(timezone.utc)-latest).total_seconds()<=3600)
        (value,)=last_scores
    except (ValueError,TypeError,OverflowError):
        return fail(ar,'ما قدرت أتأكد من تقدير حديث لمؤشر Kp.', 'A recent NOAA estimate for the Kp index could not be verified.')
    lead='تقدير NOAA لمؤشر Kp' if ar else 'NOAA estimated Kp index'
    note='تقدير عالمي، مو توقع للشفق أو إنذار لمنطقتك.' if ar else 'Global estimate, not a local aurora forecast or alert.'
    return f'{lead}: {value:.2f} ({latest:%Y-%m-%d %H:%M} UTC)\n{source}\n{note}'


ROUTES=(
    ('canada-bill-metadata',canada_bill_metadata,'Parliament of Canada LEGISinfo'),
    ('noaa-kp-observation',noaa_kp_observation,'NOAA Space Weather Prediction Center'),
)
