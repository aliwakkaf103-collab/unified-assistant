#!/usr/bin/env python3
"""G01: Gmail token maintenance entrypoint.

Run on a schedule (Render cron job or local cron), e.g. daily:

    python scripts/gmail_token_maintenance.py

Refreshes expiring/expired Google access tokens for the gmail.send connection
and notifies the owner when a reconnect is needed. Exit code is always 0 for
"ran" (a broken run logs and reports counters) unless the import environment
itself is broken.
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
    from app.services.gmail_token_maintenance import run_gmail_token_maintenance

    stats = run_gmail_token_maintenance()
    print(json.dumps({"gmail_token_maintenance": stats}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
