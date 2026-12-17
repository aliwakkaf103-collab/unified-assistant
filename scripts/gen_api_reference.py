#!/usr/bin/env python3
"""J03 Generate docs/API_ENDPOINTS.generated.md from the LIVE FastAPI app (not from a hand-kept list).

  python scripts/gen_api_reference.py [output.md]     (default: docs/API_ENDPOINTS.generated.md)

Regenerate after adding routes. The hand-written docs/API_REFERENCE.md keeps the envelope and error-code rules.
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


def render(spec: dict) -> str:
    groups: dict[str, list[tuple[str, str, str, bool]]] = {}
    for path, ops in sorted(spec.get("paths", {}).items()):
        for method in METHODS:
            op = ops.get(method)
            if not op:
                continue
            tag = (op.get("tags") or ["Other"])[0]
            protected = bool(op.get("security"))
            groups.setdefault(tag, []).append((method.upper(), path, op.get("summary", ""), protected))
    total = sum(len(v) for v in groups.values())
    lines = [
        "# A30 API endpoints (generated)",
        "",
        "Generated from the running FastAPI app by `scripts/gen_api_reference.py`. Do not edit by hand.",
        f"Operations: **{total}**. The Auth column says whether the operation declares authentication in the OpenAPI document.",
        "",
    ]
    for tag in sorted(groups):
        lines += [f"## {tag}", "", "| Method | Path | Summary | Auth |", "|---|---|---|---|"]
        for method, path, summary, protected in groups[tag]:
            lines.append(f"| {method} | `{path}` | {summary.replace('|', '/')} | {'yes' if protected else 'no'} |")
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/a30_gen_api_reference.db")
    os.environ.setdefault("APP_ENV", "development")
    from app.main import app

    out = Path(argv[0]) if argv else ROOT / "docs" / "API_ENDPOINTS.generated.md"
    out.write_text(render(app.openapi()), encoding="utf-8")
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
