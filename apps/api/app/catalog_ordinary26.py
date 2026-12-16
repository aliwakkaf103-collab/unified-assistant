"""Public reference metadata; no account, download, or real-time election claims."""
from __future__ import annotations

import csv
import io
import re
from decimal import Decimal

from app import public_provider_http
from app.catalog_common import clean,fail,need


def germany_2025_turnout(text: str) -> str | None:
    if not re.fullmatch(r'(germany 2025 turnout|نسبة المشاركة بألمانيا 2025)[؟?]?',text.strip(),re.I):
        return None
    ar='المشاركة' in text
    source='https://www.bundeswahlleiterin.de/bundestagswahlen/2025/ergebnisse/opendata/btw25/csv/kerg.csv'
    try:
        raw=public_provider_http.get(source,{},text=True)
        need(isinstance(raw,str) and len(raw)<=256000)
        rows=list(csv.reader(io.StringIO(raw.lstrip('\ufeff')),delimiter=';',strict=True))
        need(9<=len(rows)<=400)
        need(rows[3][0]=='Bundestagswahl 2025' and rows[4][0]=='Amtliches Endergebnis')
        found=[r for r in rows[8:] if len(r)>8 and r[:2]==['99','Bundesgebiet']]
        need(len(found)==1 and rows[5][4]=='Wahlberechtigte' and rows[5][8]=='Wählende' and rows[7][4]==rows[7][8]=='Endgültig')
        need(rows[6][4]==rows[6][8]=='Erststimmen')
        eligible,votes=(found[0][i] for i in (4,8))
        need(all(re.fullmatch('[1-9][0-9]{5,8}',v) for v in (eligible,votes)))
        voters,total=int(votes),int(eligible)
        need(0<voters<=total<=100_000_000)
        percent=Decimal(voters)*100/Decimal(total)
    except (ValueError,TypeError,IndexError,csv.Error):
        return fail(ar,'ما قدرت أتأكد من الأرقام النهائية الرسمية لانتخابات ألمانيا 2025.', 'The official final turnout figures for Germany 2025 could not be verified.')
    lead='المشاركة بالانتخابات البرلمانية الألمانية 2025، النتيجة النهائية' if ar else 'Germany 2025 federal election turnout, official final result'
    return f'{lead}: {percent:.1f}% ({voters:,} / {total:,}).\n{source}'


def tna_magna_carta(text: str) -> str | None:
    if not re.fullmatch(r'(national archives magna carta|سجل ماغنا كارتا بالأرشيف البريطاني)[؟?]?',text.strip(),re.I):
        return None
    ar='الأرشيف' in text
    source='https://discovery.nationalarchives.gov.uk/API/records/v1/details/C3540630'
    try:
        row=public_provider_http.get(source,{})
        need(isinstance(row,dict) and row.get('id')=='C3540630' and row.get('citableReference')=='DL 10/197')
        need(row.get('coveringDates')=='1297' and isinstance(row.get('scopeContent'),dict))
        label=clean(row['scopeContent'].get('description'),120)
        need(label.startswith('Magna Carta'))
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من سجل ماغنا كارتا لعام 1297.', 'The 1297 Magna Carta archive record could not be verified.')
    note='بيانات الفهرس فقط، مو إتاحة للوثيقة الأصلية.' if ar else 'Catalog metadata only, not access to the original document.'
    return f'{label} (1297; DL 10/197).\nhttps://discovery.nationalarchives.gov.uk/details/r/C3540630\n{note}'


def conda_forge_release(text: str) -> str | None:
    m=re.fullmatch(r'(conda forge release|إصدار حزمة كوندا)\s*:\s*([a-z][a-z0-9_-]{1,38}) ([0-9]{1,4}[.][0-9]{1,4}[.][0-9]{1,4})',text.strip(),re.I)
    if not m:
        return None
    ar=m[1].startswith('إصدار');name,version=m[2].lower(),m[3]
    url=f'https://api.anaconda.org/release/conda-forge/{name}/{version}'
    try:
        row=public_provider_http.get(url,{})
        need(isinstance(row,dict) and isinstance(row.get('distributions'),list) and 1<=len(row['distributions'])<=160)
        licenses=set()
        for dist in row['distributions']:
            need(isinstance(dist,dict) and dist.get('version')==version and isinstance(dist.get('full_name'),str) and dist['full_name'].startswith(f'conda-forge/{name}/{version}/'))
            tags=dist.get('attrs')
            need(isinstance(tags,dict))
            value=tags.get('license')
            need(isinstance(value,str) and bool(re.fullmatch(r'[A-Za-z0-9(). +\-/]{1,90}',value)))
            licenses.add(value)
        need(len(licenses)==1)
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من رخصة الإصدار المطابق بفهرس conda-forge.', 'The exact conda-forge release license could not be verified.')
    note='بيانات الرخصة بس، بدون تنزيل أو تشغيل.' if ar else 'License metadata only; no package download or execution.'
    return f'{name} {version}: {next(iter(licenses))}\n{url}\n{note}'


ROUTES=(
    ('germany-2025-turnout',germany_2025_turnout,'Federal Returning Officer of Germany'),
    ('tna-magna-carta',tna_magna_carta,'UK National Archives Discovery'),
    ('conda-forge-release',conda_forge_release,'Anaconda Public Repository'),
)
