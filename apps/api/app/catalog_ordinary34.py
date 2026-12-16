"""Static educational references and a public station catalog record."""
from __future__ import annotations

import re

from app import public_provider_http
from app.catalog_common import fail,need
from app.catalog_static_page import exact_page_title


def sep_classical_logic(text: str) -> str | None:
    if not re.fullmatch(r'(sep classical logic|المنطق الكلاسيكي بموسوعة ستانفورد)[؟?]?',text.strip(),re.I):
        return None
    ar='ستانفورد' in text
    url='https://plato.stanford.edu/entries/logic-classical/'
    try:
        need(exact_page_title(url,'Classical Logic (Stanford Encyclopedia of Philosophy)'))
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من صفحة المنطق الكلاسيكي بالموسوعة.','The Classical Logic entry could not be verified in the Stanford Encyclopedia of Philosophy.')
    return f'Classical Logic (Stanford Encyclopedia of Philosophy)\n{url}'


def mathworld_pythagorean_title(text: str) -> str | None:
    if not re.fullmatch(r'(mathworld pythagorean theorem|مرجع نظرية فيثاغورس بماث وورلد)[؟?]?',text.strip(),re.I):
        return None
    ar='فيثاغورس' in text
    url='https://mathworld.wolfram.com/PythagoreanTheorem.html'
    try:
        need(exact_page_title(url,'Pythagorean Theorem -- from Wolfram MathWorld'))
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من صفحة نظرية فيثاغورس بماث وورلد.','The Pythagorean Theorem reference could not be verified in MathWorld.')
    return f'Pythagorean Theorem (Wolfram MathWorld)\n{url}'


def zurich_hb_catalog(text: str) -> str | None:
    if not re.fullmatch(r'(zurich hb station catalog|سجل محطة زيورخ الرئيسية)[؟?]?',text.strip(),re.I):
        return None
    ar='زيورخ' in text
    url='https://transport.opendata.ch/v1/locations'
    try:
        out=public_provider_http.get(url,{'query':'Zürich HB','type':'station'})
        need(isinstance(out,dict) and isinstance(out.get('stations'),list) and 1<=len(out['stations'])<=40)
        rows=[r for r in out['stations'] if isinstance(r,dict) and r.get('id')=='8503000' and r.get('name')=='Zürich HB']
        need(len(rows)==1)
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من معرّف محطة زيورخ الرئيسية.', 'The Zürich HB public station ID could not be verified.')
    note='فهرس محطة فقط، مو موعد قطار أو توفر مقاعد.' if ar else 'Station catalog only, not a departure or seat-availability check.'
    return f'Zürich HB (8503000)\n{url}?query=Z%C3%BCrich+HB&type=station\n{note}'


ROUTES=(
    ('sep-classical-logic',sep_classical_logic,'Stanford Encyclopedia of Philosophy'),
    ('mathworld-pythagorean-title',mathworld_pythagorean_title,'Wolfram MathWorld'),
    ('zurich-hb-catalog',zurich_hb_catalog,'Swiss public transport catalog'),
)
