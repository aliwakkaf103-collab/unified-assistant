"""Public entertainment metadata only, with no playback or purchase actions."""
from __future__ import annotations

import re

from app import public_provider_http
from app.catalog_common import clean,fail,need


def steam_portal2_metadata(text: str) -> str | None:
    if not re.fullmatch(r'(steam app\s*:\s*620|steam portal 2|بيانات لعبة بورتال 2 على ستيم)[؟?]?',text.strip(),re.I):
        return None
    ar='لعبة' in text
    src='https://store.steampowered.com/api/appdetails'
    try:
        row=public_provider_http.get(src,{'appids':'620','filters':'basic','cc':'us'})
        need(isinstance(row,dict) and set(row)=={'620'} and isinstance(row['620'],dict) and row['620'].get('success') is True)
        item=row['620'].get('data')
        need(isinstance(item,dict) and item.get('steam_appid')==620 and item.get('type')=='game' and item.get('name')=='Portal 2')
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من سجل لعبة بورتال 2 على ستيم.', 'The exact Portal 2 game record could not be verified in Steam.')
    note='عنوان ومعرّف بالفهرس فقط، مو سعر أو توفر للشراء.' if ar else 'Catalog title and app ID only, not price or purchase availability.'
    return f'Portal 2 (Steam app 620)\n{src}?appids=620&filters=basic&cc=us\n{note}'


def radio_bbc_world_service_directory(text: str) -> str | None:
    if not re.fullmatch(r'(radio browser bbc world service|سجل إذاعة بي بي سي العالمية)[؟?]?',text.strip(),re.I):
        return None
    ar='إذاعة' in text
    ident='c3defce9-771c-46a3-b5ed-b68487f8aceb'
    source=f'https://de1.api.radio-browser.info/json/stations/byuuid/{ident}'
    try:
        rows=public_provider_http.get(source,{})
        need(isinstance(rows,list) and len(rows)==1 and isinstance(rows[0],dict))
        row=rows[0]
        need(row.get('stationuuid')==ident and row.get('countrycode')=='GB')
        label=clean(row.get('name'),75)
        need(label=='BBC World Service')
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من سجل المحطة العامة.', 'That public station directory record could not be verified.')
    note='سجل بدليل مجتمعي، مو رابط بث أو تأكيد إنو البث شغّال.' if ar else 'Community directory record, not a stream or a verified playback claim.'
    return f'{label} (Radio Browser directory; GB)\n{source}\n{note}'


ROUTES=(
    ('steam-portal2-metadata',steam_portal2_metadata,'Steam public catalog'),
    ('radio-browser-world-service',radio_bbc_world_service_directory,'Radio Browser community directory'),
)
