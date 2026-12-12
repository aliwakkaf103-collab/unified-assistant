"""Official PyPI metadata for an exact version of a selected A30 dependency."""
from __future__ import annotations

import re

from app import public_provider_http

_COMMAND = re.compile(r'^(?P<verb>pypi version|نسخة pypi)\s*:\s*(?P<pkg>pypdf|openpyxl|fastapi|httpx) (?P<ver>[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5})$', re.I)
_BASE = 'https://pypi.org'


def lookup(text: str) -> str | None:
    if len(text)>60 or not (m := _COMMAND.fullmatch(text.strip())):
        return None
    ar, name, version = m['verb'].lower()=='نسخة pypi',m['pkg'].lower(),m['ver']
    unavailable = 'ما قدرت أتأكد من هالنسخة بـ PyPI.' if ar else 'The exact PyPI version could not be verified.'
    try:
        data = public_provider_http.get(f'{_BASE}/pypi/{name}/{version}/json',{})
    except ValueError:
        return unavailable
    info = data.get('info') if isinstance(data,dict) else None
    if not isinstance(info,dict) or str(info.get('name','')).lower()!=name or info.get('version')!=version:
        return unavailable
    notice='المصدر: PyPI. هاد سجل النسخة، مو توصية بتثبيتها.' if ar else 'Source: PyPI. Version record only, not an installation recommendation.'
    return f'{name} {version}\n{_BASE}/project/{name}/{version}/\n{notice}'
