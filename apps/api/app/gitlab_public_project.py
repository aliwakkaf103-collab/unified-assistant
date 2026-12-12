"""Public canonical GitLab project directory metadata, never files or commits."""
from __future__ import annotations

import re
import time
from functools import lru_cache

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_API = 'https://gitlab.com/api/v4/projects/'
_PROJECTS = {'inkscape': (3472737, 'inkscape/inkscape'), 'gitlab': (278964, 'gitlab-org/gitlab')}
_CMD = re.compile(r'^(?P<verb>gitlab public project|مشروع gitlab عام)\s*:\s*(?P<project>inkscape|gitlab)$', re.I | re.ASCII)


@lru_cache(maxsize=4)
def _metadata(project: str, window: int) -> tuple[str, str]:
    ident, path = _PROJECTS[project]
    row = public_provider_http.get(_API + str(ident), {})
    if (not isinstance(row, dict) or type(row.get('id')) is not int or row['id'] != ident or
            row.get('path_with_namespace') != path or row.get('visibility') != 'public'):
        raise ValueError('No matching public project.')
    name, branch = row.get('name'), row.get('default_branch')
    if not isinstance(name, str) or not (name := safe_provider_label(name, 85)):
        raise ValueError('Project name unavailable.')
    branch = branch if isinstance(branch, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,75}', branch) else ''
    return name, branch


def lookup(text: str) -> str | None:
    if len(text) > 50 or not (m := _CMD.fullmatch(text.strip())):
        return None
    key, ar = m['project'].lower(), m['verb'].lower() == 'مشروع gitlab عام'
    try:
        title, branch = _metadata(key, int(time.monotonic() // 3600))
    except ValueError:
        return 'ما قدرت أتأكد من سجل المشروع العام على GitLab.' if ar else 'A matching public GitLab project record could not be verified.'
    label = 'الفرع الافتراضي' if ar else 'Default branch'
    note = f'\n{label}: {branch}' if branch else ''
    ident, path = _PROJECTS[key]
    return f'{title} ({path}, project {ident}){note}\nhttps://gitlab.com/{path}\nSource: GitLab public project metadata.'
