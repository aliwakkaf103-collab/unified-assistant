"""Fixed museum and library references: title and exact record address only."""
from __future__ import annotations

import re

from app.catalog_common import fail,need
from app.catalog_static_page import exact_page_title


def alexandria_manuscripts_center(text: str) -> str | None:
    if not re.fullmatch(r'(alexandria manuscripts center|مرجع مركز المخطوطات بمكتبة الإسكندرية)[؟?]?',text.strip(),re.I):
        return None
    ar='الإسكندرية' in text
    url='https://www.bibalex.org/en/center/details/manuscriptscenter'
    try:
        need(exact_page_title(url,'Manuscripts Center - Bibliotheca Alexandrina',expected_og_url=url))
    except (TypeError,ValueError):
        return fail(ar,'ما قدرت أتأكد من صفحة مركز المخطوطات.', 'The Bibliotheca Alexandrina Manuscripts Center page could not be verified.')
    label='مركز المخطوطات، مكتبة الإسكندرية' if ar else 'Manuscripts Center, Bibliotheca Alexandrina'
    note='رابط مرجعي، مو تحقق من الدوام أو الزيارة.' if ar else 'Reference page, not a check of opening hours or visits.'
    return f'{label}\n{url}\n{note}'


def louvre_arch_tile_record(text: str) -> str | None:
    if not re.fullmatch(r'(louvre arched tile record|سجل بلاطة القوس في اللوفر)[؟?]?',text.strip(),re.I):
        return None
    ar='اللوفر' in text
    url='https://collections.louvre.fr/en/ark:/53355/cl010332186'
    title="Carreau provenant d'un panneau orné d'une arcade et de motifs végétaux"
    try:
        need(exact_page_title(url,f'{title} - Louvre site des collections',expected_og_url=url))
    except (TypeError,ValueError):
        return fail(ar,'ما قدرت أتأكد من سجل البلاطة في اللوفر.', 'The exact Louvre tile record could not be verified.')
    return f'{title} (Louvre cl010332186)\n{url}'


def greenwich_meridian_reference(text: str) -> str | None:
    if not re.fullmatch(r'(greenwich historic prime meridian reference|مرجع خط غرينتش التاريخي)[؟?]?',text.strip(),re.I):
        return None
    ar='غرينتش' in text
    url='https://www.rmg.co.uk/stories/time/what-prime-meridian-why-it-greenwich'
    title='What is the Prime Meridian, and why is it in Greenwich?'
    try:
        need(exact_page_title(url,title,expected_og_url=url))
    except (TypeError,ValueError):
        return fail(ar,'ما قدرت أتأكد من المرجع التاريخي لخط غرينتش.', 'The Royal Museums Greenwich meridian reference could not be verified.')
    note='مرجع تاريخي، مو قياس ملاحة أو موقع.' if ar else 'Historical reference, not a navigation or location reading.'
    return f'{title} (Royal Museums Greenwich)\n{url}\n{note}'


ROUTES=(
    ('alexandria-manuscripts-center',alexandria_manuscripts_center,'Bibliotheca Alexandrina'),
    ('louvre-arch-tile-record',louvre_arch_tile_record,'Louvre Collections'),
    ('greenwich-meridian-reference',greenwich_meridian_reference,'Royal Museums Greenwich'),
)
