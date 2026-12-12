"""E04 Memory retention policy job. NOTE (2026-12 audit): no production caller yet; row handling here is not PG-type-safe (datetimes/UUIDs flow out raw) - normalize before wiring up.

Items with a past ``expires_at`` are retired (status ``superseded``) and, per
policy, unreviewed candidates older than ``candidate_ttl_days`` are rejected.
Dry-run by default so an operator can preview.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.db import DBConnection
from app.helpers import is_past, utc_now


def _iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def run_retention(
    conn: DBConnection,
    *,
    tenant_id: str,
    candidate_ttl_days: int = 30,
    dry_run: bool = True,
    now: datetime | None = None,
) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    expired: list[str] = []
    stale_candidates: list[str] = []
    rows = conn.execute(
        "SELECT id, status, expires_at, created_at FROM memory_items WHERE tenant_id = ? AND status IN ('active', 'candidate')",
        (tenant_id,),
    ).fetchall()
    cutoff = _iso(now - timedelta(days=candidate_ttl_days))
    for r in rows:
        if r["expires_at"] and is_past(r["expires_at"]) and str(r["expires_at"]) <= _iso(now):
            expired.append(r["id"])
        elif r["status"] == "candidate" and str(r["created_at"]) < cutoff:
            stale_candidates.append(r["id"])
    if not dry_run:
        ts = utc_now()
        for item_id in expired:
            conn.execute("UPDATE memory_items SET status = 'superseded', updated_at = ? WHERE id = ? AND tenant_id = ?", (ts, item_id, tenant_id))
        for item_id in stale_candidates:
            conn.execute("UPDATE memory_items SET status = 'rejected', updated_at = ? WHERE id = ? AND tenant_id = ?", (ts, item_id, tenant_id))
    return {"dry_run": dry_run, "expired": expired, "stale_candidates": stale_candidates}
