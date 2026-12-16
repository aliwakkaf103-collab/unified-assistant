"""F04 Stale-agent recovery: stale running agents go degraded, long-degraded go to failed (re-queueable).

Every move is checked against the domain transition table before it is written.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.db import DBConnection
from app.helpers import utc_now
from domain import AgentState, validate_agent_transition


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


def plan_recovery(
    conn: DBConnection, *, tenant_id: str, stale_after_seconds: int = 90, fail_after_seconds: int = 600, now: datetime | None = None
) -> list[dict[str, str]]:
    now = now or datetime.now(timezone.utc)
    rows = conn.execute(
        "SELECT id, state, last_heartbeat_at FROM agent_instances WHERE tenant_id = ? AND state IN ('running', 'degraded')",
        (tenant_id,),
    ).fetchall()
    moves: list[dict[str, str]] = []
    for r in rows:
        hb = _parse(r["last_heartbeat_at"])
        if hb is None:
            continue
        age = (now - hb).total_seconds()
        current = AgentState(r["state"])
        target = None
        if current is AgentState.RUNNING and age > stale_after_seconds:
            target = AgentState.DEGRADED
        elif current is AgentState.DEGRADED and age > fail_after_seconds:
            target = AgentState.STOPPING  # DEGRADED cannot jump to FAILED; stop first
        if target and validate_agent_transition(current, target):
            moves.append({"id": str(r["id"]), "from": current.value, "to": target.value})
    return moves


def apply_recovery(conn: DBConnection, *, tenant_id: str, **kw: Any) -> list[dict[str, str]]:
    moves = plan_recovery(conn, tenant_id=tenant_id, **kw)
    ts = utc_now()
    applied: list[dict[str, str]] = []
    for m in moves:
        cur = conn.execute(
            "UPDATE agent_instances SET state = ?, updated_at = ? WHERE id = ? AND tenant_id = ? AND state = ?",
            (m["to"], ts, m["id"], tenant_id, m["from"]),
        )
        # Conditional update: an agent that heartbeated/changed state since planning is not reported as moved.
        if getattr(cur, "rowcount", 1) == 0:
            continue
        applied.append(m)
    return applied
