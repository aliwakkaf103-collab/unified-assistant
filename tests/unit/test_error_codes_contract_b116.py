"""B116: every ``error.code`` the API emits must be listed in the shared contract.

The single source of truth is ``packages/contracts/api-error-codes.json``:
this test fails when the API starts emitting a code that is not listed there,
and the web-side contract test (apps/web/src/api/errorCopyContractB116.test.ts)
fails when a listed code has no Arabic copy in ERROR_COPY_BY_CODE. Adding a new
error code therefore fails here first, then there until copy is written.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "apps" / "api" / "app"
CONTRACT = ROOT / "packages" / "contracts" / "api-error-codes.json"

# Emission shapes, scanned over whole file text (multiline-safe):
#   raise ApiError(404, "NOT_FOUND", ...)
#   error_response(..., code="VALIDATION_ERROR", ...) and code = "X" assignments
#   main.py's StarletteHTTPException status -> code map and its .get fallback
#   task_tree.py's `code = ... else "TENANT_BUDGET_EXCEEDED"` literal
_PATTERNS = (
    re.compile(r'ApiError\(\s*\d+\s*,\s*"([A-Z0-9_]+)"', re.S),
    re.compile(r'\bcode\s*=\s*"([A-Z0-9_]+)"'),
    re.compile(r'code_map\.get\([^)]*"([A-Z0-9_]+)"'),
    re.compile(r'\belse\s*"([A-Z0-9_]{4,})"'),
)
_CODE_MAP_BLOCK = re.compile(r"code_map\s*=\s*\{(.*?)\}", re.S)


def _emitted_codes() -> set[str]:
    found: set[str] = set()
    for path in sorted(APP.rglob("*.py")):
        if "__pycache__" in str(path):
            continue
        text = path.read_text(encoding="utf-8")
        for pattern in _PATTERNS:
            found.update(pattern.findall(text))
        for block in _CODE_MAP_BLOCK.findall(text):
            found.update(re.findall(r'"([A-Z0-9_]+)"', block))
    return found


def test_contract_is_sorted_unique_list() -> None:
    codes = json.loads(CONTRACT.read_text(encoding="utf-8"))
    assert isinstance(codes, list) and all(isinstance(c, str) for c in codes)
    assert codes == sorted(set(codes)), "api-error-codes.json must stay sorted and unique"


def test_every_emitted_code_is_in_the_contract() -> None:
    emitted = _emitted_codes()
    # Scanner sanity guard: a silently broken pattern must not pass empty.
    assert len(emitted) >= 30, f"scanner found only {len(emitted)} codes; a pattern likely broke"
    listed = set(json.loads(CONTRACT.read_text(encoding="utf-8")))
    missing = emitted - listed
    assert not missing, (
        "API emits error codes missing from packages/contracts/api-error-codes.json: "
        + ", ".join(sorted(missing))
        + " — add them there, then add Arabic copy in apps/web/src/api/errorCopy.ts"
    )
