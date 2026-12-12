"""Data-table header cells carry scope="col".

Found 2026-12-03: every <th> in the app's data tables was a bare <th> with no
scope, so screen readers must guess the header association; explicit
scope="col" makes each header unambiguously a column header (WCAG 1.3.1).
"""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_all_table_headers_have_col_scope():
    offenders = []
    for tsx in SRC.rglob("*.tsx"):
        text = tsx.read_text()
        for m in re.finditer(r"<th(?![\w-])([^>]*)>", text):
            if "scope=" not in m.group(1):
                offenders.append(f"{tsx.relative_to(SRC)}: <th{m.group(1)}>")
    assert offenders == [], f"{len(offenders)} <th> without scope: {offenders[:5]}"
