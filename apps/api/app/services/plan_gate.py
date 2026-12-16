"""Multi-agent op 11: cancel a whole plan atomically, and the first-run approval gate.

A plan created with require_approval=true sits in 'pending_approval' (the parent) and the worker
skips its children until POST /tasks/{id}/approve-plan. Reject cancels the plan. cancel-plan marks
every non-terminal child cancelled in one UPDATE (running ones too: no further handoff) and is
idempotent. POST /tasks/{id}/run is the explicit "start now" step and is refused (409) while the
plan is awaiting approval or the task is cancelled/terminal.
"""
from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.db import DBConnection, db_session
from app.deps import ApiError, require_perm
from domain import TenantContext
from app.envelope import ok_response
from app.helpers import record_audit_event, require_uuid, utc_now

TERMINAL = ("completed", "failed", "cancelled", "expired")
GATE_PENDING = "pending_approval"

router = APIRouter()


class PlanDecisionRequest(BaseModel):
    reason: str = Field(default="", max_length=500)


def _lock_suffix(conn: DBConnection) -> str:
    return " FOR UPDATE" if conn.dialect == "postgresql" else ""


def _get_task(conn: DBConnection, task_id: str, tenant_id: str, *, lock: bool = False) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM tasks WHERE id = ? AND tenant_id = ?" + (_lock_suffix(conn) if lock else ""),  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
        (task_id, tenant_id),
    ).fetchone()
    if not row:
        raise ApiError(404, "NOT_FOUND", "Task not found")
    return dict(row)


def _placeholders(n: int) -> str:
    return ",".join("?" for _ in range(n))


def cancel_plan_rows(conn: DBConnection, *, parent: dict[str, Any], tenant_id: str, reason: str) -> tuple[list[str], bool]:
    """Cancel every non-terminal child (and the parent rollup) in the caller's transaction.

    Returns (cancelled child ids, parent_changed). Terminal children are never touched."""
    now = utc_now()
    pid = str(parent["id"])
    kids = conn.execute(
        "SELECT id, status FROM tasks WHERE parent_task_id = ? AND tenant_id = ?" + _lock_suffix(conn),  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
        (pid, tenant_id),
    ).fetchall()
    live = [str(k["id"]) for k in kids if k["status"] not in TERMINAL]
    detail = json.dumps({"reason": reason or "plan cancelled", "cancelled_with_plan": pid})
    if live:
        conn.execute(
            f"UPDATE tasks SET status = 'cancelled', cancel_requested_at = ?, locked_by = NULL, lock_expires_at = NULL, "  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
            f"error_detail = ?, updated_at = ? WHERE tenant_id = ? AND id IN ({_placeholders(len(live))}) "
            f"AND status NOT IN ('completed','failed','cancelled','expired')",
            (now, detail, now, tenant_id, *live),
        )
    parent_changed = parent["status"] not in TERMINAL
    if parent_changed:
        conn.execute(
            "UPDATE tasks SET status = 'cancelled', cancel_requested_at = ?, locked_by = NULL, lock_expires_at = NULL, "
            "error_detail = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (now, detail, now, pid, tenant_id),
        )
    return live, parent_changed


def _plan_parent(conn: DBConnection, parent_id: str, tenant_id: str) -> dict[str, Any]:
    parent = _get_task(conn, parent_id, tenant_id, lock=True)
    if parent.get("parent_task_id"):
        raise ApiError(409, "CONFLICT", "This task is a child; use its plan parent")
    return parent


def _audit(conn: DBConnection, ctx: TenantContext, action: str, parent_id: str, metadata: dict[str, Any]) -> None:
    record_audit_event(
        conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action=action,
        resource_type="task", resource_id=parent_id, outcome="success",
        correlation_id=ctx.correlation_id, trace_id=ctx.trace_id, metadata=metadata,
    )


def create_gate(conn: DBConnection, *, tenant_id: str, parent_id: str, user_id: str, now: str) -> None:
    """Called by plan creation: park the parent in pending_approval and record the gate."""
    conn.execute(
        "UPDATE tasks SET status = 'pending_approval', updated_at = ? WHERE id = ? AND tenant_id = ?",
        (now, parent_id, tenant_id),
    )
    conn.execute(
        "INSERT INTO plan_gates (id, tenant_id, parent_task_id, state, requested_by, created_at, updated_at) "
        "VALUES (?, ?, ?, 'pending', ?, ?, ?)",
        (str(uuid4()), tenant_id, parent_id, user_id, now, now),
    )


def _decide_gate(conn: DBConnection, *, tenant_id: str, parent_id: str, state: str, user_id: str, reason: str) -> None:
    now = utc_now()
    conn.execute(
        "UPDATE plan_gates SET state = ?, decided_by = ?, decided_at = ?, reason = ?, updated_at = ? "
        "WHERE parent_task_id = ? AND tenant_id = ?",
        (state, user_id, now, reason, now, parent_id, tenant_id),
    )


@router.post("/api/v1/tasks/{parent_id}/cancel-plan", summary="Cancel every non-terminal child of a plan", tags=["Tasks"])
def cancel_plan(
    request: Request,
    parent_id: str,
    body: PlanDecisionRequest | None = None,
    ctx: TenantContext = Depends(require_perm("task:write")),
):
    parent_id = require_uuid(parent_id, "parent_id")
    reason = (body.reason if body else "") or ""
    with db_session(tenant_id=ctx.tenant_id) as conn:
        parent = _plan_parent(conn, parent_id, ctx.tenant_id)
        cancelled, parent_changed = cancel_plan_rows(conn, parent=parent, tenant_id=ctx.tenant_id, reason=reason)
        if cancelled or parent_changed:
            _audit(conn, ctx, "plan.cancelled", parent_id, {"cancelled_count": len(cancelled), "reason": reason[:200]})
        status = "cancelled" if parent_changed else parent["status"]
    return ok_response(request, {
        "parent_id": parent_id, "parent_status": status, "cancelled_count": len(cancelled), "cancelled_ids": cancelled,
    })


@router.post("/api/v1/tasks/{parent_id}/approve-plan", summary="Approve a plan so its first child can run", tags=["Tasks"])
def approve_plan(
    request: Request,
    parent_id: str,
    body: PlanDecisionRequest | None = None,
    ctx: TenantContext = Depends(require_perm("approval:decide")),
):
    parent_id = require_uuid(parent_id, "parent_id")
    reason = (body.reason if body else "") or ""
    with db_session(tenant_id=ctx.tenant_id) as conn:
        parent = _plan_parent(conn, parent_id, ctx.tenant_id)
        if parent["status"] != GATE_PENDING:
            raise ApiError(409, "PLAN_NOT_PENDING", f"Plan is {parent['status']}, not awaiting approval")
        now = utc_now()
        conn.execute("UPDATE tasks SET status = 'blocked', updated_at = ? WHERE id = ? AND tenant_id = ?", (now, parent_id, ctx.tenant_id))
        _decide_gate(conn, tenant_id=ctx.tenant_id, parent_id=parent_id, state="approved", user_id=ctx.user_id, reason=reason)
        _audit(conn, ctx, "plan.approved", parent_id, {"reason": reason[:200]})
    return ok_response(request, {"parent_id": parent_id, "parent_status": "blocked", "approved": True})


@router.post("/api/v1/tasks/{parent_id}/reject-plan", summary="Reject a plan awaiting approval (cancels it)", tags=["Tasks"])
def reject_plan(
    request: Request,
    parent_id: str,
    body: PlanDecisionRequest | None = None,
    ctx: TenantContext = Depends(require_perm("approval:decide")),
):
    parent_id = require_uuid(parent_id, "parent_id")
    reason = (body.reason if body else "") or ""
    with db_session(tenant_id=ctx.tenant_id) as conn:
        parent = _plan_parent(conn, parent_id, ctx.tenant_id)
        if parent["status"] != GATE_PENDING:
            raise ApiError(409, "PLAN_NOT_PENDING", f"Plan is {parent['status']}, not awaiting approval")
        cancelled, _ = cancel_plan_rows(conn, parent=parent, tenant_id=ctx.tenant_id, reason=reason or "plan rejected")
        _decide_gate(conn, tenant_id=ctx.tenant_id, parent_id=parent_id, state="rejected", user_id=ctx.user_id, reason=reason)
        _audit(conn, ctx, "plan.rejected", parent_id, {"cancelled_count": len(cancelled), "reason": reason[:200]})
    return ok_response(request, {"parent_id": parent_id, "parent_status": "cancelled", "rejected": True, "cancelled_count": len(cancelled)})


@router.post("/api/v1/tasks/{task_id}/run", status_code=202, summary="Start a pending task now (gate-aware)", tags=["Tasks"])
def run_task(request: Request, task_id: str, ctx: TenantContext = Depends(require_perm("task:write"))):
    task_id = require_uuid(task_id, "task_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        task = _get_task(conn, task_id, ctx.tenant_id, lock=True)
        gated = task["status"] == GATE_PENDING
        if task.get("parent_task_id"):
            parent = _get_task(conn, str(task["parent_task_id"]), ctx.tenant_id)
            gated = gated or parent["status"] == GATE_PENDING
        if gated:
            raise ApiError(409, "PLAN_APPROVAL_REQUIRED", "The plan needs approval before any task can run")
        if task["status"] not in ("pending", "queued"):
            raise ApiError(409, "CONFLICT", f"Task is {task['status']}; only a pending task can be started")
        now = utc_now()
        conn.execute("UPDATE tasks SET status = 'queued', updated_at = ? WHERE id = ? AND tenant_id = ?", (now, task_id, ctx.tenant_id))
    return ok_response(request, {"id": task_id, "status": "queued"}, status_code=202)


def register_plan_gate_routes(app) -> None:
    for r in router.routes:
        app.add_api_route(r.path, r.endpoint, methods=list(r.methods), status_code=r.status_code, summary=r.summary, tags=r.tags)
