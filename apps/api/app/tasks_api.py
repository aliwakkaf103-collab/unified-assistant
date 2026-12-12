"""Task routes: /api/v1/tasks CRUD, cancel, retry and natural-language planning.

Extracted from main.py 2026-12-06 (route-group split, audit item 8). Handlers
unchanged; deps come from the shared modules, not from main.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from uuid import uuid4

from fastapi import Body, Depends, Header, Query, Request

from app.analytics import capture_event
from app.db import db_session
from app.deps import ApiError, TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import (
    dump_model,
    enqueue_outbox_event,
    get_idempotency_record,
    hash_payload,
    iso_utc,
    record_audit_event,
    require_uuid,
    save_idempotency_record,
    utc_now,
)
from app.observability import log_event, metrics
from app.services.plan_gate import create_gate as create_plan_gate
from app.services.budget import release_reservations_for_task
from app.services.plan_subtasks import create_subtasks_from_plan
from app.services.planner import build_execution_plan
from contracts import PlanExecuteRequest, TaskCancelRequest, TaskCreateRequest, TaskUpdateRequest
from policies.taint import apply_taint, load_input
from domain import AutonomyLevel, TaskStatus, validate_task_transition
from domain.intent import parse_intent


def register_tasks(app) -> None:
    app.post("/api/v1/tasks", status_code=202, summary="Create task", tags=["Tasks"])(_create_task)
    app.get("/api/v1/tasks", summary="List tasks", tags=["Tasks"])(_list_tasks)
    app.get("/api/v1/tasks/{task_id}", summary="Get task details", tags=["Tasks"])(_get_task)
    app.post("/api/v1/tasks/{task_id}/cancel", status_code=202, summary="Cancel task", tags=["Tasks"])(_cancel_task)
    app.patch("/api/v1/tasks/{task_id}", summary="Edit a task that has not started (title, priority, note)", tags=["Tasks"])(_update_task)
    app.delete("/api/v1/tasks/{task_id}", summary="Delete a task that is not running (owner)", tags=["Tasks"])(_delete_task)
    app.post("/api/v1/tasks/{task_id}/complete", summary="Mark a task that has not started as done by the owner", tags=["Tasks"])(_complete_task)
    app.post("/api/v1/tasks/{task_id}/retry", status_code=202, summary="Retry a failed/expired/cancelled task", tags=["Tasks"])(_retry_task)
    app.post("/api/v1/tasks/plan", summary="Parse natural-language intent and generate execution plan", tags=["Tasks"])(_plan_from_prompt)


def _create_task(
    request: Request,
    body: TaskCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=200),
    ctx: TenantContext = Depends(require_perm("task:write")),
):
    req_hash = hash_payload(dump_model(body))
    with db_session(tenant_id=ctx.tenant_id) as conn:
        if idempotency_key:
            existing_idem = get_idempotency_record(conn, tenant_id=ctx.tenant_id, idempotency_key=idempotency_key)
            if existing_idem:
                if existing_idem["request_hash"] != req_hash:
                    raise ApiError(409, "CONFLICT", "Idempotency-Key reused with different payload")
                cached = existing_idem["response_body"]
                return ok_response(
                    request,
                    cached if isinstance(cached, dict) else json.loads(cached),
                    status_code=existing_idem["response_status"],
                )

        project_id = require_uuid(body.project_id, "project_id")
        proj = conn.execute("SELECT id FROM projects WHERE id = ? AND tenant_id = ?", (project_id, ctx.tenant_id)).fetchone()
        if not proj:
            raise ApiError(404, "NOT_FOUND", "Project not found")

        dep_inputs: list[dict[str, Any]] = []
        for dep_id in body.dependencies:
            dep = conn.execute("SELECT id, input FROM tasks WHERE id = ? AND tenant_id = ?", (dep_id, ctx.tenant_id)).fetchone()
            if not dep:
                raise ApiError(404, "NOT_FOUND", f"Dependency task {dep_id} not found")
            dep_inputs.append(load_input(dep["input"]))
        # Taint spreads from dependencies (their output feeds this task) and never clears.
        task_input_value = apply_taint(body.input, *dep_inputs)

        task_id = str(uuid4())
        operation_id = str(uuid4())
        now = utc_now()
        initial_status = TaskStatus.BLOCKED.value if body.dependencies else TaskStatus.PENDING.value

        conn.execute(
            """
            INSERT INTO tasks
                (id, tenant_id, project_id, created_by, title, task_type, priority, status, input, budget_max_usd, operation_id, deadline_at, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                task_id,
                ctx.tenant_id,
                body.project_id,
                ctx.user_id,
                body.title,
                body.task_type,
                body.priority,
                initial_status,
                json.dumps(task_input_value, ensure_ascii=False),
                body.budget_max_usd,
                operation_id,
                body.deadline_at,
                now,
                now,
            ),
        )
        for dep_id in body.dependencies:
            conn.execute(
                "INSERT INTO task_dependencies (tenant_id, task_id, depends_on_task_id, created_at) VALUES (?, ?, ?, ?)",
                (ctx.tenant_id, task_id, dep_id, now),
            )

        enqueue_outbox_event(
            conn,
            tenant_id=ctx.tenant_id,
            source="ai.tasks",
            event_type="task.created.v1",
            aggregate_type="task",
            aggregate_id=task_id,
            correlation_id=ctx.correlation_id,
            data={"task_id": task_id, "project_id": body.project_id, "priority": body.priority},
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="task.created",
            resource_type="task",
            resource_id=task_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
        result = {"id": task_id, "status": initial_status, "operation_id": operation_id, "created_at": now}
        if idempotency_key:
            save_idempotency_record(
                conn,
                tenant_id=ctx.tenant_id,
                idempotency_key=idempotency_key,
                method="POST",
                path="/api/v1/tasks",
                request_hash=req_hash,
                response_status=202,
                response_body=result,
            )
    capture_event(
        "task_created",
        ctx.user_id,
        {"initial_status": initial_status, "has_dependencies": bool(body.dependencies)},
    )
    return ok_response(request, result, status_code=202)


def _list_tasks(
    request: Request,
    project_id: str | None = None,
    status: str | None = Query(default=None, pattern=r"^(" + "|".join(s.value for s in TaskStatus) + r")$"),
    task_type: str | None = None,
    sort_order: str = Query(default="desc", pattern=r"^(asc|desc)$"),
    cursor: str | None = None,
    limit: int = Query(default=25, ge=1, le=100),
    ctx: TenantContext = Depends(require_perm("task:read")),
):
    if project_id:
        project_id = require_uuid(project_id, "project_id")
    op = "<" if sort_order == "desc" else ">"
    order = "DESC" if sort_order == "desc" else "ASC"
    with db_session(tenant_id=ctx.tenant_id) as conn:
        query = "SELECT * FROM tasks WHERE tenant_id = ?"
        params: list[Any] = [ctx.tenant_id]
        if project_id:
            query += " AND project_id = ?"
            params.append(project_id)
        if status:
            query += " AND status = ?"
            params.append(status)
        if task_type:
            query += " AND task_type = ?"
            params.append(task_type)
        if cursor:
            query += f" AND created_at {op} ?"
            params.append(cursor)
        query += f" ORDER BY created_at {order} LIMIT ?"
        params.append(limit + 1)
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    next_cursor = str(rows[limit - 1]["created_at"]) if len(rows) > limit else None
    return ok_response(request, {"items": rows[:limit], "next_cursor": next_cursor})


def _get_task(request: Request, task_id: str, ctx: TenantContext = Depends(require_perm("task:read"))):
    task_id = require_uuid(task_id, "task_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ? AND tenant_id = ?", (task_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "NOT_FOUND", "Task not found")
    data = dict(row)
    for key, value in data.items():
        if isinstance(value, datetime):
            data[key] = iso_utc(value)
        elif isinstance(value, (dict, list)):
            data[key] = json.dumps(value)
    return ok_response(request, data)


def _cancel_task(
    request: Request,
    task_id: str,
    body: TaskCancelRequest = Body(default_factory=TaskCancelRequest),
    ctx: TenantContext = Depends(require_perm("task:write")),
):
    task_id = require_uuid(task_id, "task_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ? AND tenant_id = ?", (task_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Task not found")
        current = TaskStatus(row["status"])
        if not validate_task_transition(current, TaskStatus.CANCELLED):
            raise ApiError(409, "CONFLICT", f"Cannot cancel task in status {current.value}")
        now = utc_now()
        if row["locked_by"] and current in {TaskStatus.RUNNING, TaskStatus.RETRYING}:
            conn.execute(
                "UPDATE tasks SET cancel_requested_at = ?, error_detail = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
                (now, json.dumps({"reason": body.reason}), now, task_id, ctx.tenant_id),
            )
            final_status = current.value
        else:
            conn.execute(
                "UPDATE tasks SET status = 'cancelled', cancel_requested_at = ?, error_detail = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
                (now, json.dumps({"reason": body.reason}), now, task_id, ctx.tenant_id),
            )
            release_reservations_for_task(conn, tenant_id=ctx.tenant_id, task_id=task_id)
            final_status = "cancelled"
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="task.cancelled",
            resource_type="task",
            resource_id=task_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
            metadata={"reason": body.reason},
        )
    return ok_response(request, {"id": task_id, "status": final_status, "cancel_requested_at": now}, status_code=202)


EDITABLE_STATUSES = ("pending", "blocked", "queued", "awaiting_approval", "pending_approval")


def _update_task(
    request: Request,
    task_id: str,
    body: TaskUpdateRequest,
    ctx: TenantContext = Depends(require_perm("task:write")),
):
    """Edit title, priority and note while no worker owns the task."""
    task_id = require_uuid(task_id, "task_id")
    if body.title is None and body.priority is None and body.notes is None:
        raise ApiError(422, "VALIDATION_ERROR", "Nothing to change")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT status, input, locked_by FROM tasks WHERE id = ? AND tenant_id = ?", (task_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Task not found")
        if row["status"] not in EDITABLE_STATUSES or row["locked_by"]:
            raise ApiError(409, "CONFLICT", f"Only tasks that have not started can be edited (current: {row['status']})")
        try:
            inp = json.loads(row["input"]) if isinstance(row["input"], str) else dict(row["input"] or {})
        except ValueError:
            inp = {}
        if body.notes is not None:
            inp["notes"] = body.notes
        now = utc_now()
        sets, params = ["input = ?", "updated_at = ?"], [json.dumps(inp, ensure_ascii=False), now]
        if body.title is not None:
            sets.append("title = ?")
            params.append(body.title)
        if body.priority is not None:
            sets.append("priority = ?")
            params.append(body.priority)
        # The SET clause interpolates only the fixed column literals above
        # (input/updated_at/title/priority); every value is a bound parameter.
        # No request data reaches the SQL string itself.
        conn.execute(f"UPDATE tasks SET {', '.join(sets)} WHERE id = ? AND tenant_id = ?", params + [task_id, ctx.tenant_id])  # nosec B608
        record_audit_event(
            conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="task.updated", resource_type="task", resource_id=task_id,
            outcome="success", correlation_id=ctx.correlation_id, trace_id=ctx.trace_id,
            metadata={"fields": [k for k in ("title", "priority", "notes") if getattr(body, k) is not None]},
        )
    return ok_response(request, {"id": task_id, "updated": True})


def _complete_task(request: Request, task_id: str, ctx: TenantContext = Depends(require_perm("task:write"))):
    """Owner marks a not-yet-started task as done (a manual to-do). Running tasks are never touched."""
    task_id = require_uuid(task_id, "task_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT status, locked_by FROM tasks WHERE id = ? AND tenant_id = ?", (task_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Task not found")
        if row["status"] not in EDITABLE_STATUSES or row["locked_by"]:
            raise ApiError(409, "CONFLICT", f"Only tasks that have not started can be marked done (current: {row['status']})")
        now = utc_now()
        done = conn.execute(
            "UPDATE tasks SET status = 'completed', completed_at = ?, result = ?, updated_at = ? WHERE id = ? AND tenant_id = ? AND locked_by IS NULL AND status IN ('pending','blocked','queued','awaiting_approval','pending_approval')",
            (now, json.dumps({"completed_by": "owner"}), now, task_id, ctx.tenant_id),
        )
        if done.rowcount != 1:
            raise ApiError(409, "CONFLICT", "The task just started, so it cannot be marked done")
        release_reservations_for_task(conn, tenant_id=ctx.tenant_id, task_id=task_id)
        record_audit_event(
            conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="task.completed_by_owner", resource_type="task", resource_id=task_id,
            outcome="success", correlation_id=ctx.correlation_id, trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": task_id, "status": "completed"})


DELETABLE_STATUSES = EDITABLE_STATUSES + ("completed", "failed", "cancelled", "expired")


def _delete_task(request: Request, task_id: str, ctx: TenantContext = Depends(require_perm("task:write"))):
    """Owner deletes a task that is not running. A task other records still point to is refused, not forced."""
    task_id = require_uuid(task_id, "task_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT status, locked_by, title FROM tasks WHERE id = ? AND tenant_id = ?", (task_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Task not found")
        if row["status"] not in DELETABLE_STATUSES or row["locked_by"]:
            raise ApiError(409, "CONFLICT", f"A running task cannot be deleted (current: {row['status']}). Cancel it first.")
        kids = conn.execute("SELECT 1 FROM tasks WHERE parent_task_id = ? AND tenant_id = ? LIMIT 1", (task_id, ctx.tenant_id)).fetchone()
        if kids:
            raise ApiError(409, "CONFLICT", "This task has sub-tasks, so it cannot be deleted")
        try:
            conn.execute("DELETE FROM tasks WHERE id = ? AND tenant_id = ?", (task_id, ctx.tenant_id))
        except Exception as exc:  # noqa: BLE001 - FK RESTRICT from history rows
            raise ApiError(409, "CONFLICT", "Other records still refer to this task, so it cannot be deleted") from exc
        record_audit_event(
            conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="task.deleted", resource_type="task", resource_id=task_id,
            outcome="success", correlation_id=ctx.correlation_id, trace_id=ctx.trace_id, metadata={"title": str(row["title"])[:80]},
        )
    return ok_response(request, {"id": task_id, "deleted": True})


def _retry_task(
    request: Request,
    task_id: str,
    ctx: TenantContext = Depends(require_perm("task:write")),
):
    """Requeue a finished-unsuccessfully task: back to pending with locks,
    retry scheduling and error detail cleared so the worker claims it fresh."""
    task_id = require_uuid(task_id, "task_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT status FROM tasks WHERE id = ? AND tenant_id = ?", (task_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Task not found")
        if row["status"] not in ("failed", "expired", "cancelled"):
            raise ApiError(409, "CONFLICT", f"Only failed, expired or cancelled tasks can be retried (current: {row['status']})")
        now = utc_now()
        conn.execute(
            """
            UPDATE tasks
            SET status = 'pending', error_detail = NULL, result = NULL, next_retry_at = NULL,
                locked_by = NULL, locked_at = NULL, lock_expires_at = NULL, cancel_requested_at = NULL,
                started_at = NULL, completed_at = NULL, updated_at = ?
            WHERE id = ? AND tenant_id = ?
            """,
            (now, task_id, ctx.tenant_id),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="task.retried",
            resource_type="task",
            resource_id=task_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": task_id, "status": "pending"}, status_code=202)


def _plan_from_prompt(
    request: Request,
    body: PlanExecuteRequest,
    ctx: TenantContext = Depends(require_perm("task:write")),
):
    if body.require_approval and not (body.auto_create_task and body.create_subtasks):
        raise ApiError(422, "VALIDATION_ERROR", "require_approval needs auto_create_task and create_subtasks")
    parsed = parse_intent(body.prompt)
    plan = build_execution_plan(
        parsed,
        scope=body.project_id,
        autonomy_level=AutonomyLevel(body.autonomy_level),
        remaining_budget=body.budget_max_usd,
    )
    if plan.blocked:
        raise ApiError(403, "POLICY_DENIED", plan.block_reason or "Action is prohibited")

    if plan.is_ambiguous:
        return ok_response(request, {"intent": parsed.to_dict(), "plan": plan.to_dict(), "task": None})

    created_task = None
    if body.auto_create_task:
        task_id = str(uuid4())
        op_id = str(uuid4())
        now = utc_now()
        project_id = require_uuid(body.project_id, "project_id")  # malformed ids 500 on PG otherwise
        with db_session(tenant_id=ctx.tenant_id) as conn:
            proj = conn.execute("SELECT id FROM projects WHERE id = ? AND tenant_id = ?", (project_id, ctx.tenant_id)).fetchone()
            if not proj:
                raise ApiError(404, "NOT_FOUND", "Project not found")
            conn.execute(
                """
                INSERT INTO tasks
                    (id, tenant_id, project_id, created_by, title, task_type, priority, status, input, plan_json, budget_max_usd, operation_id, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 2, 'pending', ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    ctx.tenant_id,
                    project_id,
                    ctx.user_id,
                    parsed.goal[:280],
                    parsed.intent_type,
                    json.dumps({"risk_level": parsed.risk_level, "autonomy_level": body.autonomy_level}, ensure_ascii=False),
                    json.dumps(plan.to_dict(), ensure_ascii=False),
                    body.budget_max_usd,
                    op_id,
                    now,
                    now,
                ),
            )
            enqueue_outbox_event(
                conn,
                tenant_id=ctx.tenant_id,
                source="ai.tasks",
                event_type="task.planned.v1",
                aggregate_type="task",
                aggregate_id=task_id,
                correlation_id=ctx.correlation_id,
                data={"task_id": task_id, "intent_type": parsed.intent_type, "risk_level": parsed.risk_level},
            )
            log_event("task.planned", tenant_id=ctx.tenant_id, task_id=task_id, intent_type=parsed.intent_type)
            metrics.inc("tasks.planned")
            subtasks = []
            if body.create_subtasks:
                subtasks = create_subtasks_from_plan(
                    conn,
                    tenant_id=ctx.tenant_id,
                    project_id=project_id,
                    user_id=ctx.user_id,
                    parent_task_id=task_id,
                    plan=plan.to_dict(),
                    task_type=parsed.intent_type,
                    task_input={"risk_level": parsed.risk_level, "autonomy_level": body.autonomy_level},
                    budget_max_usd=body.budget_max_usd,
                    now=now,
                )
            if body.require_approval and subtasks:
                create_plan_gate(conn, tenant_id=ctx.tenant_id, parent_id=task_id, user_id=ctx.user_id, now=now)
        created_task = {"id": task_id, "status": "pending_approval" if (body.require_approval and subtasks) else ("blocked" if subtasks else "pending"), "operation_id": op_id, "created_at": now}
        if body.create_subtasks:
            created_task["subtasks"] = subtasks

    return ok_response(request, {"intent": parsed.to_dict(), "plan": plan.to_dict(), "task": created_task})


