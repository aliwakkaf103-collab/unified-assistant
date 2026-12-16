"""Fixed general software documentation lookups with no code execution."""
from __future__ import annotations

from app.catalog_static_page import fixed_document_reference


def sqlite_about(text: str) -> str | None:
    return fixed_document_reference(text,r'(sqlite official overview|مرجع تعريفي عن إس كيو لايت)',
                      'https://www.sqlite.org/about.html','About SQLite','About SQLite (SQLite Project)')


def git_status_manual(text: str) -> str | None:
    return fixed_document_reference(text,r'(git status official reference|مرجع أمر git status|مرجع أمر حالة غت)',
                      'https://git-scm.com/docs/git-status','Git - git-status Documentation',
                      'git-status documentation (Git Project)')


def postgresql_19_numeric_types(text: str) -> str | None:
    url='https://www.postgresql.org/docs/19/datatype-numeric.html'
    return fixed_document_reference(text,r'(postgresql 19 numeric types reference|مرجع الأنواع الرقمية في بوستغرس 19)',url,
                      'PostgreSQL: Documentation: 19: 8.1. Numeric Types',
                      'PostgreSQL 19 documentation, 8.1. Numeric Types',expected_og_url=url)


ROUTES=(
    ('sqlite-official-overview',sqlite_about,'SQLite Project'),
    ('git-status-reference',git_status_manual,'Git Project Documentation'),
    ('postgresql-19-numeric-types',postgresql_19_numeric_types,'PostgreSQL Documentation'),
)
