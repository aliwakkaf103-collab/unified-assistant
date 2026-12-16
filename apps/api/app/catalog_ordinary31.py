"""Public programming and completed sporting-event metadata."""
from __future__ import annotations

import re
from datetime import datetime

from app import public_provider_http
from app.catalog_common import clean,fail,need


def bbc_programme_metadata(text: str) -> str | None:
    m=re.fullmatch(r'(bbc programme|برنامج بي بي سي|شو اسم برنامج بي بي سي)\s*:\s*([bpm][0-9a-z]{7})',text.strip(),re.I)
    if not m:
        return None
    ar='بي بي سي' in m[1]; pid=m[2].lower()
    source=f'https://www.bbc.co.uk/programmes/{pid}.json'
    try:
        row=public_provider_http.get(source,{})
        need(isinstance(row,dict) and isinstance(row.get('programme'),dict))
        programme=row['programme']
        kind=programme.get('type')
        need(programme.get('pid')==pid and kind in ('brand','series','episode','clip'))
        title=clean(programme.get('title'),100)
        need(bool(title))
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من معرّف هالبرنامج بسجل بي بي سي.','That BBC programme ID could not be verified in the catalog.')
    note='بيانات فهرس فقط، مو تأكيد توفر التشغيل.' if ar else 'Catalog metadata only, not a playback availability claim.'
    return f'{title} ({kind}; {pid})\n{source}\n{note}'


def openf1_historic_british_meeting(text: str) -> str | None:
    if not re.fullmatch(r'(openf1 british meeting 2023|سجل سباق بريطانيا 2023 فورمولا 1)[؟?]?',text.strip(),re.I):
        return None
    ar='بريطانيا' in text
    source='https://api.openf1.org/v1/meetings'
    try:
        rows=public_provider_http.get(source,{'year':'2023','country_name':'United Kingdom'})
        need(isinstance(rows,list) and len(rows)==1 and isinstance(rows[0],dict))
        row=rows[0]
        need(row.get('meeting_key')==1214 and row.get('country_name')=='United Kingdom' and row.get('year')==2023 and row.get('meeting_name')=='British Grand Prix')
        stamp=row.get('date_start')
        need(isinstance(stamp,str) and bool(re.fullmatch(r'2023-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\+00:00',stamp)))
        start=datetime.fromisoformat(stamp).date()
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من سجل لقاء بريطانيا التاريخي.', 'That historic British Grand Prix meeting could not be verified in OpenF1.')
    note='تاريخ بداية اللقاء ككل حسب الفهرس، مو ساعة بداية السباق أو حجز.' if ar else 'Archived meeting start date, not race start time or ticket information.'
    return f'British Grand Prix (OpenF1 1214): {start}.\n{source}?year=2023&country_name=United+Kingdom\n{note}'


ROUTES=(
    ('bbc-programme',bbc_programme_metadata,'BBC programme catalog'),
    ('openf1-british-meeting-2023',openf1_historic_british_meeting,'OpenF1 historical meeting catalog'),
)
