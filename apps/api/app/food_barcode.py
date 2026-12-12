"""On-demand Open Food Facts product name, not nutrition or allergy guidance."""
from __future__ import annotations

import re

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_COMMAND = re.compile(r'^(?P<verb>food barcode|باركود الغذاء)\s*:?\s*(?P<code>[0-9]{8}|[0-9]{12,14})$', re.I)
_BASE = 'https://world.openfoodfacts.org'


def _valid(code: str) -> bool:
    return sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(reversed(code))) % 10 == 0


def lookup(text: str) -> str | None:
    if len(text) > 50 or not (m := _COMMAND.fullmatch(text.strip())):
        return None
    ar, code = m['verb'] == 'باركود الغذاء', m['code']
    if not _valid(code):
        return 'الباركود مو صالح.' if ar else 'This barcode is not valid.'
    failure = 'ما قدرت أتأكد من اسم المنتج من Open Food Facts.' if ar else 'Open Food Facts could not verify the product name.'
    try:
        data = public_provider_http.get(f'{_BASE}/api/v2/product/{code}.json', {'fields':'code,product_name'})
    except ValueError:
        return failure
    product = data.get('product') if isinstance(data, dict) and data.get('status') == 1 else None
    if not isinstance(product, dict) or str(product.get('code')) != code or not isinstance(product.get('product_name'), str):
        return failure
    name = safe_provider_label(product['product_name'], 170)
    if not name:
        return failure
    note = 'بيانات مجتمعية من Open Food Facts. تأكّد من الغلاف.' if ar else 'Community data from Open Food Facts. Check the package.'
    return f'{name}\n{_BASE}/product/{code}\n{note}'
