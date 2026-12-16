"""Small public reads; no individual NPI records or external instructions."""
from __future__ import annotations

import re

from app import public_provider_http
from app.catalog_common import clean, fail, need


def _valid_npi(number: str) -> bool:
    digits = '80840' + number
    return sum(sum(divmod(int(digit) * (2 if i % 2 else 1), 10)) for i, digit in enumerate(reversed(digits))) % 10 == 0


def npi_organization(text: str) -> str | None:
    m=re.fullmatch(r'(npi|npi provider|معرّف منشأة صحية)\s*:\s*([12][0-9]{9})',text.strip(),re.I)
    if not m:
        return None
    ar='منشأة' in m[1]
    number=m[2]
    if not _valid_npi(number):
        return fail(ar,'رقم NPI ما اجتاز تدقيق الرقم.','The NPI failed its digit check.')
    try:
        row=public_provider_http.get('https://npiregistry.cms.hhs.gov/api/',{'version':'2.1','enumeration_type':'NPI-2','number':number})
        need(isinstance(row,dict) and row.get('result_count')==1 and isinstance(row.get('results'),list) and len(row['results'])==1 and isinstance(row['results'][0],dict))
        result=row['results'][0]
        need(str(result.get('number'))==number and result.get('enumeration_type')=='NPI-2' and isinstance(result.get('basic'),dict))
        label=clean(result['basic'].get('organization_name'),100)
        state=result['basic'].get('status')
        need(bool(label) and state in ('A','D'))
    except (ValueError,TypeError):
        return fail(ar,'ما لقيت سجل منشأة مطابق. البحث للمؤسسات فقط.','No matching organization record was verified. This lookup is for organizations only.')
    detail = ('فعّال' if state=='A' else 'غير فعّال') if ar else ('active' if state=='A' else 'deactivated')
    note = 'سجل منشأة فقط، ما بيأكد التوافر أو قبول التأمين.' if ar else 'Organization registry only, not proof of availability or insurance acceptance.'
    return f'{label} ({number}): {detail}\nhttps://npiregistry.cms.hhs.gov/\n{note}'


def random_fact(text: str) -> str | None:
    if not re.fullmatch(r'(random fact|معلومة عشوائية)[؟?]?',text.strip(),re.I):
        return None
    ar='معلومة' in text
    try:
        row=public_provider_http.get('https://uselessfacts.jsph.pl/api/v2/facts/random',{'language':'en'})
        need(isinstance(row,dict) and row.get('language')=='en' and isinstance(row.get('id'),str) and bool(re.fullmatch(r'[a-f0-9]{32}',row['id'])))
        item=clean(row.get('text'),220)
        need(bool(item) and '[' not in item and ']' not in item)
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أجيب معلومة ترفيهية من المصدر.','The trivia feed did not return a usable item.')
    heading='معلومة من موجز ترفيهي، مو تدقيق مستقل:' if ar else 'Trivia feed item, not independently fact-checked:'
    return f'{heading}\n"{item}"\nhttps://uselessfacts.jsph.pl/'


ROUTES=(
    ('npi-provider',npi_organization,'CMS NPI Registry'),
    ('random-fact',random_fact,'Useless Facts'),
)
