"""F03 Worker heartbeat dashboard feed: per-agent liveness rows for a tenant."""
#NOTE (2026-12 audit): no production caller yet. Output ids/states are now normalized to str (PG UUID-safe).

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.db import DBConnection
from app.helpers import is_past  # noqa: F401  (re-exported style helper for callers)


def _parse(ts: Any) -> datetime | None:
    if ts is None:
        return None
    if isinstance(ts, datetime):
        return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def build_heartbeat_feed(
    conn: DBConnection, *, tenant_id: str, stale_after_seconds: int = 90, now: datetime | None = None
) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    rows = conn.execute(
        "SELECT id, state, last_heartbeat_at FROM agent_instances WHERE tenant_id = ? ORDER BY created_at, id",
        (tenant_id,),
    ).fetchall()
    agents: list[dict[str, Any]] = []
    summary = {"healthy": 0, "stale": 0, "never": 0, "idle": 0}
    for r in rows:
        hb = _parse(r["last_heartbeat_at"])
        age = None if hb is None else max(0, int((now - hb).total_seconds()))
        if r["state"] not in ("running", "waiting", "degraded", "starting"):
            status = "idle"
        elif age is None:
            status = "never"
        elif age > stale_after_seconds:
            status = "stale"
        else:
            status = "healthy"
        summary[status] += 1
        agents.append({"id": str(r["id"]), "state": str(r["state"]), "heartbeat_age_seconds": age, "status": status})
    return {"tenant_id": tenant_id, "generated_at": now.isoformat().replace("+00:00", "Z"), "summary": summary, "agents": agents}
