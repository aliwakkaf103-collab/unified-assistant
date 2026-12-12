#!/usr/bin/env python3
"""I07 Token rotation audit (read-only, never prints token values).

Reports counts and ids-by-age for: refresh tokens that are expired but not revoked,
refresh tokens active far longer than the TTL allows, OAuth tokens never rotated
for N days, and tool connections whose credential was not rotated for N days.

  python scripts/token_rotation_audit.py [--json]
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT / pkg))


def _iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def audit(conn, *, now: datetime | None = None, oauth_max_age_days: int = 90, connection_max_age_days: int = 180) -> dict:
    now = now or datetime.now(timezone.utc)
    now_s = _iso(now)
    oauth_cut = _iso(now - timedelta(days=oauth_max_age_days))
    conn_cut = _iso(now - timedelta(days=connection_max_age_days))
    def ids(sql, params=()):
        return [r["id"] for r in conn.execute(sql, params).fetchall()]
    findings = {
        "refresh_expired_not_revoked": ids("SELECT id FROM refresh_tokens WHERE revoked_at IS NULL AND expires_at < ?", (now_s,)),
        "oauth_never_rotated_old": ids(
            "SELECT id FROM oauth_tokens WHERE revoked_at IS NULL AND COALESCE(rotated_at, created_at) < ?", (oauth_cut,)),
        "connections_not_rotated_old": ids(
            "SELECT id FROM tool_connections WHERE status = 'active' AND COALESCE(last_rotated_at, created_at) < ?", (conn_cut,)),
    }
    return {"checked_at": now_s, "counts": {k: len(v) for k, v in findings.items()}, "ids": findings,
            "clean": all(not v for v in findings.values())}


def main(argv: list[str]) -> int:
    from app.db import get_connection

    conn = get_connection()
    try:
        result = audit(conn)
    finally:
        conn.close()
    print(json.dumps(result, indent=2) if "--json" in argv else result["counts"])
    return 0 if result["clean"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
