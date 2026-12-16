"""New ordinary references; not part of the historical recovery roster."""
from __future__ import annotations

import re
from datetime import date,datetime,timezone
from xml.etree import ElementTree

from app import public_provider_http
from app.catalog_common import clean, fail, need

_LEGIS='http://www.legislation.gov.uk/namespaces/legislation'
_META='http://www.legislation.gov.uk/namespaces/metadata'
_DC='http://purl.org/dc/elements/1.1/'
_HOST='https://www.legislation.gov.uk'


def uk_act_metadata(text: str) -> str | None:
    m=re.fullmatch(r'(uk act metadata|بيانات قانون بريطاني)\s*:\s*([12][0-9]{3})/([1-9][0-9]{0,2})',text.strip(),re.I)
    if not m:
        return None
    ar=m[1].startswith('بيانات')
    year,chapter=m[2],m[3]
    try:
        need(1963<=int(year)<=datetime.now(timezone.utc).year)
        path=f'/ukpga/{year}/{chapter}/introduction'
        body=public_provider_http.get(_HOST+path+'/data.xml',{},text=True)
        need(isinstance(body,str) and len(body)<=256000 and not re.search(r'<!\s*(?:doctype|entity)\b',body,re.I))
        root=ElementTree.fromstring(body)
        need(root.tag==f'{{{_LEGIS}}}Legislation')
        metadata=root.find(f'{{{_META}}}Metadata')
        need(metadata is not None)
        ident=metadata.findtext(f'{{{_DC}}}identifier')
        need(ident in (_HOST+path,'http://www.legislation.gov.uk'+path))
        attrs={key:metadata.find(f'.//{{{_META}}}{key}') for key in ('DocumentMainType','Year','Number','EnactmentDate')}
        need(all(v is not None for v in attrs.values()))
        need(attrs['DocumentMainType'].get('Value')=='UnitedKingdomPublicGeneralAct' and attrs['Year'].get('Value')==year and attrs['Number'].get('Value')==chapter)
        title=clean(metadata.findtext(f'{{{_DC}}}title'),125)
        stamp=attrs['EnactmentDate'].get('Date')
        need(bool(title) and isinstance(stamp,str) and bool(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',stamp)))
        enacted=date.fromisoformat(stamp)
        need(enacted.year==int(year) and enacted<=datetime.now(timezone.utc).date())
    except (ValueError,TypeError,ElementTree.ParseError):
        return fail(ar,'ما قدرت أتأكد من بيانات هالقانون بالسجل الرسمي.','The requested Act metadata could not be verified in the official register.')
    caveat='بيانات سجل فقط، مو تأكيد إن المواد بعدها نافذة أو تفسير قانوني.' if ar else 'Register metadata only, not a statement of current force or legal advice.'
    return f'{title} ({year} c. {chapter}), {enacted}\n{_HOST+path}\n{caveat}'


ROUTES=(('uk-act-metadata',uk_act_metadata,'UK Legislation Register'),)
