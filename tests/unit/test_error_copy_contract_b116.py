"""B116: every error code the API emits has Arabic (and English) copy in the web app.

The web client maps envelope `error.code` to localized text in
`apps/web/src/api/errorCopy.ts` (ERROR_COPY_BY_CODE). A new API code without a
row there used to fall back silently to the HTTP status line; this test fails
instead, so the copy lands with the code.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
API_APP = ROOT / "apps/api/app"
ERROR_COPY = ROOT / "apps/web/src/api/errorCopy.ts"

CODE_ARG = re.compile(r'code="([A-Z_0-9]+)"')
APIERROR_ARG = re.compile(r'ApiError\(\s*\d+\s*,\s*"([A-Z_0-9]+)"')
ROW = re.compile(r'^\s{2}([A-Z_0-9]+):\s*\{\s*ar:\s*"([^"]+)",\s*en:\s*"([^"]+)"\s*\}', re.M)


def api_codes() -> set[str]:
    codes: set[str] = set()
    for path in sorted(API_APP.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        codes.update(CODE_ARG.findall(text))
        codes.update(APIERROR_ARG.findall(text))
    return codes


def web_copy_rows() -> dict[str, tuple[str, str]]:
    return {m.group(1): (m.group(2), m.group(3)) for m in ROW.finditer(ERROR_COPY.read_text(encoding="utf-8"))}


def test_every_api_error_code_has_localized_copy() -> None:
    codes = api_codes()
    assert len(codes) >= 30, f"expected the API's full code list, got {len(codes)}"
    rows = web_copy_rows()
    missing = sorted(c for c in codes if c not in rows)
    assert not missing, f"API error codes without web copy: {missing}"


def test_copy_rows_have_non_empty_ar_and_en() -> None:
    rows = web_copy_rows()
    assert rows, "no rows parsed from ERROR_COPY_BY_CODE"
    for code, (ar, en) in rows.items():
        assert ar.strip(), f"{code}: empty Arabic copy"
        assert en.strip(), f"{code}: empty English copy"


def test_arabic_copy_has_no_latin_letters() -> None:
    # Brand names that legitimately stay Latin inside Arabic copy.
    allowed = ("Google",)
    for code, (ar, _en) in web_copy_rows().items():
        scrubbed = ar
        for brand in allowed:
            scrubbed = scrubbed.replace(brand, "")
        assert not re.search(r"[A-Za-z]", scrubbed), f"{code}: Latin letters in Arabic copy"
