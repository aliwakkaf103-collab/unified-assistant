"""F10 Agent run timeline: ordered, human-readable events for one task (task lifecycle + audit trail + approvals)."""
#NOTE (2026-12 audit): no production caller yet. Timestamps are normalized to ISO text so ordering/JSON are PG-safe.

from __future__ import annotations

from typing import Any

from app.db import DBConnection
from app.helpers import parse_json_field


def _ts(value: Any) -> Any:
    """datetime (PG) -> ISO text so events sort consistently with SQLite text and serialize to JSON."""
    return value.isoformat() if hasattr(value, "isoformat") else value


def build_run_timeline(conn: DBConnection, *, tenant_id: str, task_id: str) -> dict[str, Any] | None:
    task = conn.execute("SELECT * FROM tasks WHERE id = ? AND tenant_id = ?", (task_id, tenant_id)).fetchone()
    if not task:
        return None
    task = dict(task)
    events: list[dict[str, Any]] = [{"at": _ts(task["created_at"]), "kind": "task", "label": "created", "detail": task["title"]}]
    if task.get("started_at"):
        events.append({"at": _ts(task["started_at"]), "kind": "task", "label": "started", "detail": f"attempt {task['attempt_count']}"})
    for a in conn.execute(
        "SELECT action, outcome, occurred_at, metadata FROM audit_events WHERE tenant_id = ? AND resource_id = ?",
        (tenant_id, task_id),
    ).fetchall():
        events.append({"at": _ts(a["occurred_at"]), "kind": "audit", "label": a["action"], "detail": a["outcome"],
                       "meta": parse_json_field(a["metadata"], default={})})
    for p in conn.execute(
        "SELECT action_type, status, created_at, decided_at FROM approval_requests WHERE tenant_id = ? AND task_id = ?",
        (tenant_id, task_id),
    ).fetchall():
        events.append({"at": _ts(p["created_at"]), "kind": "approval", "label": f"approval requested: {p['action_type']}", "detail": "pending"})
        if p["decided_at"]:
            events.append({"at": _ts(p["decided_at"]), "kind": "approval", "label": f"approval {p['status']}", "detail": p["action_type"]})
    if task.get("completed_at"):
        events.append({"at": _ts(task["completed_at"]), "kind": "task", "label": task["status"], "detail": task.get("error_detail") or ""})
    events.sort(key=lambda e: (str(e["at"]), e["kind"]))
    return {"task_id": task_id, "status": task["status"], "cost_usd": float(task["cost_usd"] or 0), "events": events}
