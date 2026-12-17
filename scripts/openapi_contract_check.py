#!/usr/bin/env python3
"""J06 OpenAPI contract completeness check.

Compares the committed openapi.yaml with what the running FastAPI app generates:
operations missing from the file, operations only in the file, and operations without
a summary or tag.  Exit 1 if anything differs.

  python scripts/openapi_contract_check.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers",
            "packages/persona", "packages/helpers", "packages/jobs"):
    sys.path.insert(0, str(ROOT / pkg))

METHODS = ("get", "post", "put", "patch", "delete")


def operations(spec: dict) -> set[tuple[str, str]]:
    return {(p, m.upper()) for p, ops in (spec.get("paths") or {}).items() for m in ops if m in METHODS}


def undocumented(spec: dict) -> list[str]:
    bad = []
    for path, ops in (spec.get("paths") or {}).items():
        for m, op in ops.items():
            if m in METHODS and (not op.get("summary") or not op.get("tags")):
                bad.append(f"{m.upper()} {path}")
    return sorted(bad)


def compare(live: dict, filed: dict) -> dict[str, list]:
    a, b = operations(live), operations(filed)
    return {
        "missing_from_file": sorted(a - b),
        "only_in_file": sorted(b - a),
        "no_summary_or_tag": undocumented(live),
    }


def load_live() -> dict:
    os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/a30_openapi_check.db")
    os.environ.setdefault("APP_ENV", "development")
    from app.main import app

    return app.openapi()


def load_file(path: Path | None = None) -> dict:
    import yaml  # PyYAML: dev/CI only, not a runtime dependency

    return yaml.safe_load((path or ROOT / "openapi.yaml").read_text(encoding="utf-8"))


def main() -> int:
    result = compare(load_live(), load_file())
    for key, items in result.items():
        print(f"{key}: {len(items)}")
        for item in items:
            print("  ", item)
    return 0 if not any(result.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
