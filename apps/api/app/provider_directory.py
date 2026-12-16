"""Offline quick-start examples for explicitly enabled public-source lookups."""
from __future__ import annotations

import re

from app import historical_catalog_examples, new_catalog_examples
from app.catalog_scope_hold import HELD_ORIGINAL_IDS

_HELP = {
    'public source examples', 'public data help', 'show public source examples',
    'what public sources can i use', 'which public sources are enabled',
    'أمثلة مصادر عامة', 'امثلة مصادر عامة', 'مساعدة المصادر العامة',
    'شو المصادر العامة المتاحة', 'شو في أمثلة للمصادر العامة', 'وين أمثلة المصادر العامة',
}
_RESTORED_HELP = {
    'restored source examples', 'which restored sources can i use',
    'أمثلة المصادر المسترجعة', 'امثلة المصادر المسترجعة', 'شو أمثلة المصادر اللي رجعت',
}
_PAGE_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹','01234567890123456789')
_EXAMPLES = (
    ('france-commune', 'French commune by code', 'بلدية فرنسية بالرمز', 'fr commune: 69123', 'بلدية فرنسية: 69123'),
    ('crossref', 'Citation by DOI', 'مرجع بحث برقم DOI', 'doi: 10.1038/nature12373', 'مرجع DOI: 10.1038/nature12373'),
    ('open-library', 'Book edition by ISBN', 'طبعة كتاب برقم ISBN', 'isbn: 9780140328721', 'كتاب ISBN: 9780140328721'),
    ('govuk-bank-holidays', 'UK bank holiday listing by date and region', 'عطلة مصرفية بريطانية حسب التاريخ والمنطقة', 'uk bank holiday: scotland 2026-12-28', 'عطلة مصرفية بريطانية: scotland 2026-12-28'),
    ('frankfurter-fx', 'Historical exchange-rate reference', 'سعر صرف مرجعي تاريخي', 'fx reference: EUR USD 2024-05-15', 'سعر صرف مرجعي: EUR USD 2024-05-15'),
    ('unesco-intangible-heritage', 'UNESCO intangible heritage entry', 'سجل للتراث غير المادي', 'unesco heritage entry: 01956 en', 'تراث يونسكو: 01956 en'),
    ('nasa-power-solar', 'Historical solar irradiation estimate', 'تقدير تاريخي للإشعاع الشمسي', 'solar history: damascus 2024-05', 'شمس تاريخية: دمشق 2024-05'),
    ('unhcr-syrian-refugees', 'Historical UNHCR national refugee figure', 'عدد اللاجئين على مستوى البلد حسب UNHCR', 'unhcr syrian refugees: JOR 2024', 'لاجئون سوريون UNHCR: JOR 2024'),
    ('hdx-syria-education', 'Syria education dataset citation', 'مرجع بيانات التعليم بسوريا', 'hdx syria education', 'بيانات HDX عن تعليم سوريا'),
) + new_catalog_examples.EXAMPLES


_PAGE_SIZE = 6
_SELECTOR = re.compile(r'([a-z][a-z0-9-]{0,47})')


def _restored_examples() -> tuple:
    from app import public_catalog_registry

    labels={slug:label for slug,_,label in public_catalog_registry.ROUTES}
    result=[]
    for slug,phrase in historical_catalog_examples.HISTORICAL_EXAMPLES.items():
        if slug not in labels:
            continue
        arabic_name,arabic_phrase=historical_catalog_examples.ARABIC_EXAMPLES.get(slug,(labels[slug],phrase))
        result.append((slug,labels[slug],arabic_name,phrase,arabic_phrase))
    return tuple(sorted(result))


def lookup(text: str, enabled: bool, allowed: frozenset[str] | None) -> str | None:
    heads=_HELP | _RESTORED_HELP
    preview = ' '.join(text[:105].strip().lower().split())
    ar_preview = any('\u0600' <= char <= '\u06ff' for char in preview.split(':',1)[0])
    invalid = 'اكتب معرّف مصدر مفعّل بعد النقطتين.' if ar_preview else 'Use an enabled source ID after the colon.'
    if len(text) > 100:
        head,colon,_ = preview.partition(':')
        return invalid if colon and head.strip() in heads else None
    key = preview.rstrip('?؟')
    head, separator, selected = key.partition(':')
    target = None
    page = 1
    if separator:
        if head.strip() not in heads:
            return None
        if not _SELECTOR.fullmatch(selected.strip()):
            return invalid
        target = selected.strip()
    elif key not in heads:
        head, space, number = key.rpartition(' ')
        number = number.translate(_PAGE_DIGITS)
        if not space or head not in heads or not re.fullmatch(r'[1-9][0-9]?',number):
            return None
        page = int(number)
    ar = any('\u0600' <= char <= '\u06ff' for char in key)
    if not enabled or not allowed:
        return 'ما في مصادر عامة مفعّلة لهالطلبات.' if ar else 'No public-source lookups are enabled for these requests.'
    restored=head.strip() in _RESTORED_HELP
    eligible=_restored_examples() if restored else _EXAMPLES
    examples = [(item[0], item[2], item[4]) if ar else (item[0], item[1], item[3])
                for item in eligible if item[0] in allowed and item[0] not in HELD_ORIGINAL_IDS and (target is None or item[0] == target)]
    if not examples:
        return 'ما في أمثلة جاهزة للمصادر المفعّلة.' if ar else 'No examples are listed for the public sources currently enabled.'
    pages = (len(examples)+_PAGE_SIZE-1)//_PAGE_SIZE
    if page > pages:
        return 'ما في صفحة أمثلة بهالرقم.' if ar else 'There is no examples page with that number.'
    if restored:
        title='أمثلة للمصادر المسترجعة والمفعّلة' if ar else 'Examples for enabled restored sources'
    else:
        title='أمثلة للمصادر العامة المفعّلة' if ar else 'Examples for enabled public sources'
    command=('أمثلة المصادر المسترجعة' if restored else 'أمثلة مصادر عامة') if ar else ('restored source examples' if restored else 'public source examples')
    start=(page-1)*_PAGE_SIZE
    lines=[title if pages==1 else f'{title} ({page}/{pages})',
           *(f'{name} [{slug}]: {example}' for slug,name,example in examples[start:start+_PAGE_SIZE])]
    if ar and restored and any(slug not in historical_catalog_examples.ARABIC_EXAMPLES for slug,_,_ in examples[start:start+_PAGE_SIZE]):
        lines.append('بعض أمثلة هالصفحة بالإنكليزي.')
    if target is None:
        lines.append(f'لعرض مثال محدد: {command}: معرّف المصدر' if ar else f'For one example: {command}: SOURCE-ID')
    if page < pages:
        lines.append(f'الصفحة التالية: {command} {page+1}' if ar else f'Next page: {command} {page+1}')
    return '\n'.join(lines)
