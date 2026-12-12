"""Public Syria education dataset citation from the HDX catalog, not data rows."""
from __future__ import annotations

import re
import time
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_API = 'https://data.humdata.org/api/3/action/package_show'
_ID = 'unesco-data-for-syrian-arab-republic'
_SOURCE = 'https://data.humdata.org/dataset/' + _ID
_CMD = re.compile(r'^(?:hdx syria education|بيانات hdx عن تعليم سوريا)$', re.I | re.ASCII)


@lru_cache(maxsize=2)
def _citation(window: int) -> tuple[str, str]:
    response = public_provider_http.get(_API, {'id': _ID})
    if not isinstance(response, dict) or response.get('success') is not True:
        raise ValueError('HDX catalog unavailable.')
    row = response.get('result')
    if (not isinstance(row, dict) or row.get('name') != _ID or row.get('private') is not False or
            row.get('is_requestdata_type') is not False or row.get('state') != 'active' or row.get('license_id') != 'cc-by-igo'):
        raise ValueError('No verified public licensed HDX result.')
    title, provider = (safe_provider_label(v, 165) if isinstance(v := row.get(k), str) else '' for k in ('title', 'dataset_source'))
    if not title or provider != 'UNESCO Institute for Statistics (UIS)':
        raise ValueError('Catalog citation invalid.')
    return title, provider


def lookup(text: str) -> str | None:
    if len(text) > 55 or not _CMD.fullmatch(text.strip()):
        return None
    ar = text.strip().lower().startswith('بيانات')
    try:
        title, provider = _citation(int(time.monotonic() // 3600))
    except ValueError:
        return 'ما قدرت أتأكد من سجل بيانات التعليم بسوريا على HDX.' if ar else 'The public Syria education catalog record could not be verified in HDX.'
    note = 'سجل الفهرس فقط. ما تم جلب الجداول أو الملفات.' if ar else 'Catalog listing only; no data rows or files fetched.'
    return f'{title}\n{provider}\n{_SOURCE}\nSource: Humanitarian Data Exchange (HDX). Listed licence: CC BY-IGO.\n{note}'
