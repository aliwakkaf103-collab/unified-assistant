"""M7 slice 3: supervised handoff gate for the worker (flag A30_SUPERVISED_HANDOFF, off by default).

A plan step may carry `handoff_to`. When the flag is on, the step is checked by
supervise_handoff. A denial blocks the task with the reason (no retry), writes an
audit event, an in-app notification and a Telegram message to the linked owner.
"""
from __future__ import annotations

import json
import os
from typing import Any

from worker.agents import supervise_handoff


def enabled() -> bool:
    return os.environ.get("A30_SUPERVISED_HANDOFF", "").strip().lower() in {"1", "true", "yes"}


def check_step(*, task_type_agent: str, step: dict[str, Any], visited: set[str]) -> dict[str, Any] | None:
    """Return a denial decision, or None when no handoff is requested or it is allowed."""
    target = step.get("handoff_to")
    if not enabled() or not target:
        return None
    decision = supervise_handoff(from_agent=task_type_agent, to_agent=str(target), visited_agents=set(visited))
    return None if decision["allowed"] else {**decision, "to_agent": str(target), "from_agent": task_type_agent}


def block_task(conn: Any, *, tenant_id: str, task: Any, worker_id: str, decision: dict[str, Any], now: str, notify: Any, telegram: Any = None) -> bool:
    """Mark the task blocked with the denial reason. Returns False if the lease was lost."""
    detail = {"reason": "handoff_denied", "why": decision["reason"], "from": decision["from_agent"], "to": decision["to_agent"]}
    cur = conn.execute(
        "UPDATE tasks SET status = 'blocked', error_detail = ?, locked_by = NULL, lock_expires_at = NULL, updated_at = ? WHERE id = ? AND tenant_id = ? AND locked_by = ?",
        (json.dumps(detail), now, str(task["id"]), tenant_id, worker_id),
    )
    if getattr(cur, "rowcount", 1) == 0:
        return False
    text = f"Task blocked: handoff {decision['from_agent']} -> {decision['to_agent']} denied ({decision['reason']})."
    notify(conn, tenant_id=tenant_id, user_id=str(task["created_by"]), title="Task blocked", body=text, task_id=str(task["id"]), now=now)
    if telegram is not None:
        try:
            row = conn.execute("SELECT chat_id FROM telegram_links WHERE tenant_id = ? AND user_id = ? AND revoked_at IS NULL", (tenant_id, str(task["created_by"]))).fetchone()
            if row:
                telegram(str(row["chat_id"]), text)
        except Exception:  # noqa: BLE001 - never break the worker loop
            pass
    return True
