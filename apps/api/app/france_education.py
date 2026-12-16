"""French education directory record by exact UAI, with no contact details."""
from __future__ import annotations

import re
import time
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_API = 'https://data.education.gouv.fr/api/explore/v2.1/catalog/datasets/fr-en-annuaire-education/records'
_SOURCE = 'https://www.data.gouv.fr/datasets/annuaire-de-leducation'
_ID = 'identifiant_de_l_etablissement'
_LABELS = ('nom_etablissement', 'type_etablissement', 'nom_commune')
_CMD = re.compile(r'^(?P<verb>fr school uai|مؤسسة تعليمية فرنسية)\s*:\s*(?P<uai>[0-9]{7}[A-Z])$', re.I | re.ASCII)


@lru_cache(maxsize=128)
def _directory(uai: str, window: int) -> tuple[str, str, str]:
    params = {'where': f'{_ID}="{uai}"', 'select': ','.join((_ID, *_LABELS)), 'limit': 2}
    body = public_provider_http.get(_API, params)
    if not isinstance(body, dict) or type(body.get('total_count')) is not int or body['total_count'] != 1:
        raise ValueError('No unique UAI listing.')
    rows = body.get('results')
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(row := rows[0], dict) or row.get(_ID) != uai:
        raise ValueError('Directory response mismatch.')
    fields = tuple(safe_provider_label(v, 130) if isinstance(v := row.get(key), str) else '' for key in _LABELS)
    if not all(fields):
        raise ValueError('Directory fields missing.')
    return fields[0], fields[1], fields[2]


def lookup(text: str) -> str | None:
    if len(text) > 60 or not (m := _CMD.fullmatch(text.strip())):
        return None
    uai, ar = m['uai'].upper(), m['verb'] == 'مؤسسة تعليمية فرنسية'
    try:
        name, kind, town = _directory(uai, int(time.monotonic() // 1800))
    except ValueError:
        return 'ما قدرت أتأكد من سجل المؤسسة لهالرمز.' if ar else 'A matching French education directory entry could not be verified.'
    source = 'DNE, Ministère de l’Éducation nationale. Licence Ouverte 2.0.'
    return f'{name} | {kind} | {town} ({uai})\n{_SOURCE}\n{source}'
