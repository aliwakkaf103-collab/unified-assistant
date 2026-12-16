#!/usr/bin/env python3
"""B115 API-endpoints drift checker.

Regenerates the endpoint reference from the LIVE FastAPI app (the same render()
scripts/gen_api_reference.py uses) and fails when the committed
docs/API_ENDPOINTS.generated.md differs — the generated-doc equivalent of
scripts/check_env_drift.py.

  python scripts/check_api_endpoints_drift.py [path]   (default: docs/API_ENDPOINTS.generated.md)

Exit 1 when the file is stale; the fix is `python scripts/gen_api_reference.py`
followed by committing the result. Sort order is deterministic: the generator
sorts paths and groups, so a clean tree never false-positives.
"""
from __future__ import annotations

import difflib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def main(argv: list[str]) -> int:
    os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/a30_check_api_endpoints_drift.db")
    os.environ.setdefault("APP_ENV", "development")
    import gen_api_reference  # importing it puts the app packages on sys.path

    from app.main import app

    committed = Path(argv[0]) if argv else ROOT / "docs" / "API_ENDPOINTS.generated.md"
    try:
        label = committed.relative_to(ROOT)
    except ValueError:
        label = committed
    expected = gen_api_reference.render(app.openapi())
    actual = committed.read_text(encoding="utf-8") if committed.exists() else ""
    if actual.rstrip("\n") == expected.rstrip("\n"):
        operations = expected.count("| `")
        print(f"OK: {label} matches the live app ({operations} operations).")
        return 0
    preview = list(
        difflib.unified_diff(
            actual.splitlines(), expected.splitlines(),
            fromfile=str(label), tofile="live app", lineterm="", n=1,
        )
    )[:40]
    for line in preview:
        print(line)
    print(
        f"FAIL: {label} is stale. Run `python scripts/gen_api_reference.py` and commit the result.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
