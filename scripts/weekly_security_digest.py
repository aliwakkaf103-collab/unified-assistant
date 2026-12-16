#!/usr/bin/env python3
"""B10: weekly security digest entrypoint.

Run weekly (Render cron or local cron):

    python scripts/weekly_security_digest.py

Builds the 7-day security digest and emails it to the owner
(A30_DIGEST_TO overrides the recipient). Always exits 0 unless the import
environment is broken; the result is printed as JSON for the cron log.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)


def main() -> int:
    from app.services.security_digest import send_weekly_digest

    result = send_weekly_digest()
    print(json.dumps({"security_digest": {"stats": result["stats"], "channel": result["channel"], "error": result["error"]}}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
