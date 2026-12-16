"""E10 Knowledge freshness flags: label active memories fresh / aging / stale by category-specific age."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.db import DBConnection

# days after which a fact of this category is "aging" and "stale"
THRESHOLDS = {"preference": (180, 365), "fact": (365, 730), "project": (30, 90), "task": (14, 45)}
DEFAULT_THRESHOLD = (180, 540)


def _parse(ts: Any) -> datetime | None:
    if isinstance(ts, datetime):
        return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def freshness_flag(category: str, updated_at: Any, *, now: datetime | None = None) -> str:
    dt = _parse(updated_at)
    if dt is None:
        return "unknown"
    age = ((now or datetime.now(timezone.utc)) - dt).days
    aging, stale = THRESHOLDS.get(category, DEFAULT_THRESHOLD)
    return "stale" if age >= stale else "aging" if age >= aging else "fresh"


def flag_memories(conn: DBConnection, *, tenant_id: str, now: datetime | None = None) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT id, subject, category, updated_at FROM memory_items WHERE tenant_id = ? AND status = 'active'",
        (tenant_id,),
    ).fetchall()
    return [{"id": r["id"], "subject": r["subject"], "category": r["category"],
             "freshness": freshness_flag(r["category"], r["updated_at"], now=now)} for r in rows]
