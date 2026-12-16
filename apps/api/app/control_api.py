"""Control group: per-tenant owner emergency stop for automation.

Ported from the Test_Ai evaluation (routers/control.py). Activating the stop
requests cancellation of running/retrying tasks (workers stop at their next
checkpoint), cancels pending tasks and queued device commands, and blocks
approval decisions with 423 EMERGENCY_STOP_ACTIVE until the owner resumes.
Resume requires typing the exact confirmation phrase so it cannot happen by
accident. In-flight provider calls and delivered device commands cannot be
recalled; the response says so.
"""
from __future__ import annotations

from typing import Any

from fastapi import Depends, Request
from pydantic import BaseModel, Field

from app.db import db_session
from app.deps import ApiError, require_perm
from app.envelope import ok_response
from app.helpers import record_audit_event, utc_now
from domain import TenantContext

RESUME_CONFIRMATION = "RESUME A30"


class EmergencyStopRequest(BaseModel):
    reason: str = Field(default="Owner activated emergency stop", max_length=500)


class EmergencyResumeRequest(BaseModel):
    confirmation: str = Field(min_length=1, max_length=40)


def register_control(app) -> None:
    app.get("/api/v1/control/automation", summary="Automation control state for this tenant", tags=["Control"])(_get_automation_control)
    app.post("/api/v1/control/emergency-stop", summary="Emergency-stop all tenant automation (owner only)", tags=["Control"])(_emergency_stop)
    app.post("/api/v1/control/emergency-resume", summary="Resume automation after an emergency stop (owner only)", tags=["Control"])(_emergency_resume)


def _get_control_row(conn: Any, tenant_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM tenant_automation_controls WHERE tenant_id = ?", (tenant_id,)
    ).fetchone()
    return dict(row) if row else None


def is_emergency_stopped(conn: Any, tenant_id: str) -> bool:
    row = _get_control_row(conn, tenant_id)
    if not row:
        return False
    val = row["emergency_stopped"]
    return bool(val)  # SQLite stores 0/1, PostgreSQL a bool


def _set_emergency_stopped(conn: Any, tenant_id: str, stopped: bool, reason: str) -> None:
    stored = stopped if conn.dialect == "postgresql" else int(stopped)
    conn.execute(
        """
        INSERT INTO tenant_automation_controls (tenant_id, emergency_stopped, reason, updated_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT (tenant_id) DO UPDATE SET emergency_stopped = ?, reason = ?, updated_at = ?
        """,
        (tenant_id, stored, reason, utc_now(), stored, reason, utc_now()),
    )


def _get_automation_control(request: Request, ctx: TenantContext = Depends(require_perm("task:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = _get_control_row(conn, ctx.tenant_id)
    return ok_response(request, {
        "emergency_stopped": bool(row["emergency_stopped"]) if row else False,
        "reason": row["reason"] if row else "",
        "scope": "tenant_automation",
        "interrupts_running_tasks": False,
    })


def _emergency_stop(request: Request, body: EmergencyStopRequest, ctx: TenantContext = Depends(require_perm("automation:control"))):
    reason = body.reason.strip() or "Owner activated emergency stop"
    with db_session(tenant_id=ctx.tenant_id) as conn:
        if conn.dialect == "postgresql":
            conn.execute("SELECT tenant_id FROM tenant_automation_controls WHERE tenant_id = ? FOR UPDATE", (ctx.tenant_id,)).fetchone()
        _set_emergency_stopped(conn, ctx.tenant_id, True, reason)
        now = utc_now()
        # Running model calls cannot be forcibly recalled; workers stop at their
        # next checkpoint when cancel_requested_at is set.
        running = conn.execute(
            "UPDATE tasks SET cancel_requested_at = COALESCE(cancel_requested_at, ?), updated_at = ? "
            "WHERE tenant_id = ? AND status IN ('running', 'retrying')",
            (now, now, ctx.tenant_id),
        ).rowcount or 0
        pending = conn.execute(
            "UPDATE tasks SET status = 'cancelled', cancel_requested_at = COALESCE(cancel_requested_at, ?), "
            "error_detail = ?, updated_at = ? WHERE tenant_id = ? AND status IN ('pending', 'queued', 'planning', 'blocked', 'awaiting_approval', 'pending_approval')",
            (now, '{"reason": "emergency_stop"}', now, ctx.tenant_id),
        ).rowcount or 0
        queued_devices = conn.execute(
            "UPDATE device_commands SET status = 'cancelled', decision_reason = ? WHERE tenant_id = ? AND status = 'queued'",
            ("emergency_stop", ctx.tenant_id),
        ).rowcount or 0
        record_audit_event(
            conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id,
            action="automation.emergency_stop", resource_type="automation", resource_id=ctx.tenant_id,
            outcome="success",
            metadata={"reason": reason, "tasks_cancel_requested": int(running), "pending_tasks_cancelled": int(pending),
                      "queued_device_commands_cancelled": int(queued_devices)},
        )
    return ok_response(request, {
        "emergency_stopped": True,
        "tasks_requested_to_cancel": int(running),
        "pending_tasks_cancelled": int(pending),
        "queued_device_commands_cancelled": int(queued_devices),
        "can_force_interrupt_provider_or_device_work": False,
        "note": "Running provider calls and already-delivered device commands cannot be recalled; they may finish or incur cost.",
    })


def _emergency_resume(request: Request, body: EmergencyResumeRequest, ctx: TenantContext = Depends(require_perm("automation:control"))):
    if body.confirmation != RESUME_CONFIRMATION:
        raise ApiError(422, "CONFIRMATION_REQUIRED", f"Type {RESUME_CONFIRMATION} exactly to resume automation")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        if not is_emergency_stopped(conn, ctx.tenant_id):
            raise ApiError(409, "NOT_STOPPED", "Emergency stop is not active")
        _set_emergency_stopped(conn, ctx.tenant_id, False, "")
        record_audit_event(
            conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id,
            action="automation.emergency_resume", resource_type="automation", resource_id=ctx.tenant_id,
            outcome="success",
        )
    return ok_response(request, {
        "emergency_stopped": False,
        "note": "Cancelled tasks and device commands are not automatically replayed.",
    })
