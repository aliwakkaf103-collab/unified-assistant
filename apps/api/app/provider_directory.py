"""Offline quick-start examples for explicitly enabled public-source lookups."""
from __future__ import annotations

_HELP = {'public source examples', 'public data help', 'أمثلة مصادر عامة', 'امثلة مصادر عامة', 'مساعدة المصادر العامة'}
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
)


def lookup(text: str, enabled: bool, allowed: frozenset[str] | None) -> str | None:
    if len(text) > 70:
        return None
    key = ' '.join(text.strip().lower().split()).rstrip('?؟')
    if key not in _HELP:
        return None
    ar = any('\u0600' <= char <= '\u06ff' for char in key)
    if not enabled or not allowed:
        return 'ما في مصادر عامة مفعّلة لهالطلبات.' if ar else 'No public-source lookups are enabled for these requests.'
    examples = [(item[2], item[4]) if ar else (item[1], item[3]) for item in _EXAMPLES if item[0] in allowed]
    if not examples:
        return 'ما في أمثلة جاهزة للمصادر المفعّلة.' if ar else 'No examples are listed for the public sources currently enabled.'
    title = 'أمثلة للمصادر العامة المفعّلة' if ar else 'Examples for enabled public sources'
    return '\n'.join([title, *(f'{name}: {example}' for name, example in examples[:6])])
