"""F07 Approval timeout handling: expire pending approvals past ``expires_at`` and release the waiting task."""
#NOTE (2026-12 audit): no production caller yet; row handling here is not PG-type-safe (datetimes/UUIDs flow out raw) - normalize before wiring up.

from __future__ import annotations

import json
from typing import Any

from app.db import DBConnection
from app.helpers import is_past, utc_now
from domain import TaskStatus, validate_task_transition


def expire_pending_approvals(conn: DBConnection, *, tenant_id: str) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT id, task_id, expires_at FROM approval_requests WHERE tenant_id = ? AND status = 'pending'",
        (tenant_id,),
    ).fetchall()
    expired: list[str] = []
    tasks_expired: list[str] = []
    ts = utc_now()
    for r in rows:
        if not is_past(r["expires_at"]):
            continue
        # Conditional update: a decision that landed first is never overwritten.
        cur = conn.execute(
            "UPDATE approval_requests SET status = 'expired', decision_reason = 'approval timed out', decided_at = ? "
            "WHERE id = ? AND tenant_id = ? AND status = 'pending'",
            (ts, r["id"], tenant_id),
        )
        if getattr(cur, "rowcount", 1) == 0:
            continue
        expired.append(str(r["id"]))
        if r["task_id"]:
            task = conn.execute("SELECT status FROM tasks WHERE id = ? AND tenant_id = ?", (r["task_id"], tenant_id)).fetchone()
            if task and validate_task_transition(TaskStatus(task["status"]), TaskStatus.EXPIRED):
                conn.execute(
                    "UPDATE tasks SET status = 'expired', error_detail = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
                    (json.dumps({"reason": "approval timed out"}), ts, r["task_id"], tenant_id),  # error_detail is jsonb on PG
                )
                tasks_expired.append(str(r["task_id"]))
    return {"expired_approvals": expired, "expired_tasks": tasks_expired}
