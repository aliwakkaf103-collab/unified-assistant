"""Public GitHub release record for a few A30 dependencies and exact tags."""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from app import public_provider_http
from app.verified_source_reply import ProviderStatus, safe_provider_label

_QUERY = re.compile(r'^(?P<verb>public release|إصدار عام)\s*:\s*(?P<project>react|vite|fastapi) (?P<tag>v?[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5})$', re.I)
_REPOS = {'react': 'react/react', 'vite': 'vitejs/vite', 'fastapi': 'fastapi/fastapi'}


def lookup(text: str, *, read_record=None) -> str | None:
    if len(text) > 65 or not (m := _QUERY.fullmatch(text.strip())):
        return None
    tag, repo = m['tag'], _REPOS[m['project'].lower()]
    ar = m['verb'] == 'إصدار عام'
    unavailable = ProviderStatus('ما قدرت أتأكد من الإصدار العام المحدّد.' if ar else 'The specified public release could not be verified.')
    try:
        row = (read_record or public_provider_http.get)(f'https://api.github.com/repos/{repo}/releases/tags/{tag}', {})
    except ValueError:
        return unavailable
    if not isinstance(row, dict) or row.get('tag_name') != tag or row.get('draft') is not False or not isinstance(row.get('html_url'), str):
        return unavailable
    link = urlsplit(row['html_url'])
    paths = {f'/{repo}/releases/tag/{tag}'}
    if link.scheme != 'https' or link.netloc != 'github.com' or link.path not in paths or link.query or link.fragment:
        return unavailable
    title = safe_provider_label(row['name'], 120) if isinstance(row.get('name'), str) else ''
    return f'{title or tag}\n{link.geturl()}\n' + ('المصدر: GitHub، سجل الإصدار العام.' if ar else 'Source: GitHub public release record.')
