"""Approval routes: GET /api/v1/approvals and POST /api/v1/approvals/{id}/decision.

Extracted from main.py 2026-12-06 (route-group split, audit item 8). Handlers
unchanged; deps come from the shared modules, not from main.
"""

from __future__ import annotations

import json
import os
from typing import Any

from fastapi import Depends, Query, Request

from app.db import db_session
from app.control_api import is_emergency_stopped
from app.deps import ApiError, TenantContext, require_perm
from app.envelope import ok_response
from app.tool_risk import preview_for
from app.helpers import (
    _decode_ts_cursor,
    _encode_ts_cursor,
    enqueue_outbox_event,
    hash_payload,
    is_past,
    parse_json_field,
    record_audit_event,
    require_uuid,
    utc_now,
)
from contracts import ApprovalDecisionRequest
from domain import TaskStatus


def register_approvals(app) -> None:
    app.get("/api/v1/approvals", summary="List approval requests", tags=["Approvals"])(_list_approvals)
    app.post("/api/v1/approvals/{approval_id}/decision", summary="Approve or reject request", tags=["Approvals"])(_decide_approval)


def _list_approvals(
    request: Request,
    status: str | None = Query(default=None, pattern=r"^(pending|approved|rejected|expired)$"),
    cursor: str | None = None,
    limit: int = Query(default=25, ge=1, le=100),
    ctx: TenantContext = Depends(require_perm("task:read")),
):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        sql = "SELECT * FROM approval_requests WHERE tenant_id = ?"
        params: list[Any] = [ctx.tenant_id]
        if status:
            sql += " AND status = ?"
            params.append(status)
        if cursor:
            # Composite "<created_at>|<id>" cursor so rows sharing a timestamp are not skipped.
            # A bare timestamp (older clients) still works.
            c_ts, _, c_id = _decode_ts_cursor(cursor).partition("|")
            if c_id:
                sql += " AND (created_at < ? OR (created_at = ? AND id < ?))"
                params.extend([c_ts, c_ts, c_id])
            else:
                sql += " AND created_at < ?"
                params.append(c_ts)
        sql += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(limit + 1)
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    for row in rows:
        row["risk"] = preview_for(row.get("action_type"))
    next_cursor = _encode_ts_cursor(rows[limit - 1]["created_at"], rows[limit - 1]["id"]) if len(rows) > limit else None
    return ok_response(request, {"items": rows[:limit], "next_cursor": next_cursor})


def _decide_approval(
    request: Request,
    approval_id: str,
    body: ApprovalDecisionRequest,
    ctx: TenantContext = Depends(require_perm("approval:decide")),
):
    approval_id = require_uuid(approval_id, "approval_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        if conn.dialect == "postgresql":
            req = conn.execute(
                "SELECT * FROM approval_requests WHERE id = ? AND tenant_id = ? FOR UPDATE",
                (approval_id, ctx.tenant_id),
            ).fetchone()
        else:
            req = conn.execute(
                "SELECT * FROM approval_requests WHERE id = ? AND tenant_id = ?",
                (approval_id, ctx.tenant_id),
            ).fetchone()
        if not req:
            raise ApiError(404, "NOT_FOUND", "Approval request not found")
        if req["status"] != "pending":
            raise ApiError(409, "CONFLICT", f"Approval already {req['status']}")
        if (
            body.decision == "approved"
            and str(req["action_type"]).startswith("soc.")
            and os.environ.get("A30_SOC_SEPARATE_AUDITOR", "").strip().lower() in {"1", "true", "yes"}
        ):
            prop = conn.execute("SELECT proposed_by FROM incident_responses WHERE approval_id = ? AND tenant_id = ?", (approval_id, ctx.tenant_id)).fetchone()
            if prop and prop["proposed_by"] and prop["proposed_by"] == ctx.user_id:
                raise ApiError(403, "POLICY_DENIED", "Separation of duties: the proposer of a SOC response cannot approve it")
        if body.decision == "approved" and is_emergency_stopped(conn, ctx.tenant_id):
            raise ApiError(423, "EMERGENCY_STOP_ACTIVE", "Cannot approve dispatch while emergency stop is active")

        now = utc_now()
        task = None
        if req["task_id"]:
            if conn.dialect == "postgresql":
                task = conn.execute(
                    "SELECT * FROM tasks WHERE id = ? AND tenant_id = ? FOR UPDATE",
                    (req["task_id"], ctx.tenant_id),
                ).fetchone()
            else:
                task = conn.execute(
                    "SELECT * FROM tasks WHERE id = ? AND tenant_id = ?",
                    (req["task_id"], ctx.tenant_id),
                ).fetchone()
            if (
                not task
                or task["status"] != TaskStatus.AWAITING_APPROVAL.value
                or task["cancel_requested_at"] is not None
            ):
                conn.execute(
                    """
                    UPDATE approval_requests
                    SET status = 'expired', decision_reason = ?
                    WHERE id = ? AND tenant_id = ? AND status = 'pending'
                    """,
                    ("Task is no longer awaiting approval", approval_id, ctx.tenant_id),
                )
                conn.commit()
                raise ApiError(409, "CONFLICT", "Task is no longer eligible for approval")

            current_payload_hash = hash_payload(parse_json_field(task["input"], default={}))
            if current_payload_hash != req["payload_hash"]:
                conn.execute(
                    """
                    UPDATE approval_requests
                    SET status = 'expired', decision_reason = ?
                    WHERE id = ? AND tenant_id = ? AND status = 'pending'
                    """,
                    ("Task input changed after approval was requested", approval_id, ctx.tenant_id),
                )
                conn.execute(
                    """
                    UPDATE tasks SET status = 'failed', error_detail = ?, updated_at = ?
                    WHERE id = ? AND tenant_id = ? AND status = 'awaiting_approval'
                    """,
                    (json.dumps({"reason": "approval_payload_mismatch"}), now, req["task_id"], ctx.tenant_id),
                )
                conn.commit()
                raise ApiError(409, "CONFLICT", "Task parameters changed; a new approval is required")

        if is_past(req["expires_at"]):
            conn.execute(
                """
                UPDATE approval_requests SET status = 'expired', decision_reason = ?
                WHERE id = ? AND tenant_id = ? AND status = 'pending'
                """,
                ("Approval request expired", approval_id, ctx.tenant_id),
            )
            if req["task_id"]:
                conn.execute(
                    """
                    UPDATE tasks SET status = 'expired', updated_at = ?
                    WHERE id = ? AND tenant_id = ? AND status = 'awaiting_approval'
                    """,
                    (now, req["task_id"], ctx.tenant_id),
                )
            conn.commit()
            raise ApiError(409, "CONFLICT", "Approval request has expired")

        updated = conn.execute(
            """
            UPDATE approval_requests
            SET status = ?, decision_reason = ?, decided_by = ?, decided_at = ?
            WHERE id = ? AND tenant_id = ? AND status = 'pending' AND expires_at >= ?
            """,
            (body.decision, body.reason, ctx.user_id, now, approval_id, ctx.tenant_id, now),
        )
        if updated.rowcount != 1:
            raise ApiError(409, "CONFLICT", "Approval request was already decided or has expired")

        if req["task_id"]:
            new_task_status = TaskStatus.RUNNING.value if body.decision == "approved" else TaskStatus.FAILED.value
            task_update = conn.execute(
                """
                UPDATE tasks SET status = ?, updated_at = ?
                WHERE id = ? AND tenant_id = ? AND status = 'awaiting_approval'
                  AND cancel_requested_at IS NULL
                """,
                (new_task_status, now, req["task_id"], ctx.tenant_id),
            )
            if task_update.rowcount != 1:
                conn.rollback()
                raise ApiError(409, "CONFLICT", "Task is no longer eligible for this approval")

        audit_id = record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action=f"approval.{body.decision}",
            resource_type="approval_request",
            resource_id=approval_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
            metadata={"reason": body.reason, "payload_hash": req["payload_hash"]},
        )
        enqueue_outbox_event(
            conn,
            tenant_id=ctx.tenant_id,
            source="ai.approvals",
            event_type="approval.decided.v1",
            aggregate_type="approval_request",
            aggregate_id=approval_id,
            correlation_id=ctx.correlation_id,
            data={"approval_id": approval_id, "decision": body.decision, "task_id": req["task_id"]},
        )
    return ok_response(request, {"id": approval_id, "status": body.decision, "audit_event_id": audit_id, "decided_at": now})


