"""Multi-agent ops 8 and 9: parent/child task view with caps, and the handoff step.

Op 8: a parent task can own at most MAX_CHILD_TASKS direct children (one level only), and the sum of
the children's budget_max_usd can never exceed the parent's budget_max_usd. The tenant daily/monthly
budget guard is applied too. Op 9: a completed task's result is copied (bounded) into another
task's input under "handoff" with an audit event. Handed-off text is untrusted data, flagged so.
"""
from __future__ import annotations

import json
import os
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.db import DBConnection, db_session
from policies.taint import apply_taint, load_input
from app.deps import ApiError, require_perm
from domain import TenantContext
from app.envelope import ok_response
from app.helpers import enqueue_outbox_event, record_audit_event, require_uuid, utc_now
from app.services.budget import BudgetExceededError, check_budget_before_execution, reserve_budget

DEFAULT_MAX_CHILDREN = 8
HANDOFF_MAX_CHARS = 4000
HANDOFF_MAX_PER_TASK = 5
INPUT_MAX_CHARS = 65536
HANDOFF_OPEN_STATUSES = ("pending", "blocked", "queued")

router = APIRouter()


def max_children() -> int:
    try:
        return max(1, min(50, int(os.environ.get("A30_MAX_CHILD_TASKS", DEFAULT_MAX_CHILDREN))))
    except ValueError:
        return DEFAULT_MAX_CHILDREN


class ChildTaskRequest(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    task_type: str = Field(default="general", min_length=1, max_length=64)
    priority: int = Field(default=3, ge=1, le=5)
    input: dict[str, Any] = Field(default_factory=dict)
    budget_max_usd: float = Field(default=0.5, gt=0, le=10_000)


class HandoffRequest(BaseModel):
    from_task_id: str = Field(min_length=1, max_length=64)
    max_chars: int = Field(default=HANDOFF_MAX_CHARS, ge=1, le=HANDOFF_MAX_CHARS)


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


def check_child_allowed(parent: dict[str, Any], siblings: list[dict[str, Any]], new_budget: float, cap: int) -> None:
    """Pure guard: raises ApiError 409 when the child cap or the parent budget would be broken."""
    if parent.get("parent_task_id"):
        raise ApiError(409, "CONFLICT", "A child task cannot have children (one level only)")
    if parent.get("status") in ("completed", "failed", "cancelled", "expired"):
        raise ApiError(409, "CONFLICT", f"Parent task is {parent['status']}; no new children")
    live = [s for s in siblings if s.get("status") != "cancelled"]
    if len(live) >= cap:
        raise ApiError(409, "CHILD_CAP_REACHED", f"A plan can have at most {cap} child tasks", {"cap": cap, "children": len(live)})
    allocated = round(sum(float(s.get("budget_max_usd") or 0) for s in live), 6)
    budget = float(parent.get("budget_max_usd") or 0)
    if allocated + new_budget > budget + 1e-9:
        raise ApiError(
            409,
            "PLAN_BUDGET_EXCEEDED",
            f"Child budgets (${allocated + new_budget:.2f}) would exceed the parent budget (${budget:.2f})",
            {"parent_budget_usd": budget, "allocated_usd": allocated, "requested_usd": new_budget},
        )


def bound_text(text: str, max_chars: int) -> tuple[str, bool]:
    if len(text) <= max_chars:
        return text, False
    return text[:max_chars], True


def _result_text(raw: Any) -> str:
    if raw is None:
        return ""
    if isinstance(raw, (dict, list)):
        return json.dumps(raw, ensure_ascii=False)
    return str(raw)


@router.post("/api/v1/tasks/{parent_id}/children", status_code=202, summary="Create a child task under a plan", tags=["Tasks"])
def create_child_task(
    request: Request,
    parent_id: str,
    body: ChildTaskRequest,
    ctx: TenantContext = Depends(require_perm("task:write")),
):
    parent_id = require_uuid(parent_id, "parent_id")
    if len(json.dumps(body.input, ensure_ascii=False, default=str)) > INPUT_MAX_CHARS:
        raise ApiError(422, "VALIDATION_ERROR", "input payload too large (max 64 KB serialized)")
    cap = max_children()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        parent = _get_task(conn, parent_id, ctx.tenant_id, lock=True)
        siblings = [dict(r) for r in conn.execute(
            "SELECT id, status, budget_max_usd FROM tasks WHERE parent_task_id = ? AND tenant_id = ?", (parent_id, ctx.tenant_id)
        ).fetchall()]
        try:
            check_child_allowed(parent, siblings, body.budget_max_usd, cap)
            check_budget_before_execution(conn, tenant_id=ctx.tenant_id, estimated_cost_usd=body.budget_max_usd)
        except (ApiError, BudgetExceededError) as exc:
            code = exc.code if isinstance(exc, ApiError) else "TENANT_BUDGET_EXCEEDED"
            record_audit_event(
                conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="task.child_rejected",
                resource_type="task", resource_id=parent_id, outcome="denied",
                correlation_id=ctx.correlation_id, trace_id=ctx.trace_id, metadata={"reason": code},
            )
            conn.commit()  # keep the denial audit row; the raise below would roll it back
            if isinstance(exc, BudgetExceededError):
                raise ApiError(409, code, str(exc))
            raise
        child_id, now = str(uuid4()), utc_now()
        conn.execute(
            """
            INSERT INTO tasks
                (id, tenant_id, project_id, parent_task_id, created_by, title, task_type, priority, status, input, budget_max_usd, operation_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?, ?)
            """,
            (child_id, ctx.tenant_id, parent["project_id"], parent_id, ctx.user_id, body.title, body.task_type, body.priority,
             json.dumps(apply_taint(body.input, load_input(parent["input"])), ensure_ascii=False), body.budget_max_usd, str(uuid4()), now, now),
        )
        reserve_budget(conn, tenant_id=ctx.tenant_id, task_id=child_id, amount_usd=float(body.budget_max_usd))
        enqueue_outbox_event(
            conn, tenant_id=ctx.tenant_id, source="ai.tasks", event_type="task.created.v1", aggregate_type="task",
            aggregate_id=child_id, correlation_id=ctx.correlation_id,
            data={"task_id": child_id, "project_id": str(parent["project_id"]), "priority": body.priority, "parent_task_id": parent_id},
        )
        record_audit_event(
            conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="task.child_created",
            resource_type="task", resource_id=child_id, outcome="success", correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id, metadata={"parent_task_id": parent_id, "budget_max_usd": body.budget_max_usd, "cap": cap},
        )
    return ok_response(request, {"id": child_id, "parent_task_id": parent_id, "status": "pending", "created_at": now}, status_code=202)


@router.get("/api/v1/tasks/{task_id}/tree", summary="Parent/child task view with budget rollup", tags=["Tasks"])
def get_task_tree(request: Request, task_id: str, ctx: TenantContext = Depends(require_perm("task:read"))):
    task_id = require_uuid(task_id, "task_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        task = _get_task(conn, task_id, ctx.tenant_id)
        root = task
        if task.get("parent_task_id"):
            root = _get_task(conn, str(task["parent_task_id"]), ctx.tenant_id)
        kids = [dict(r) for r in conn.execute(
            "SELECT id, title, task_type, status, budget_max_usd, cost_usd, created_at, completed_at, error_detail FROM tasks "
            "WHERE parent_task_id = ? AND tenant_id = ? ORDER BY created_at ASC, id ASC LIMIT 100",
            (str(root["id"]), ctx.tenant_id),
        ).fetchall()]
    by_status: dict[str, int] = {}
    for k in kids:
        by_status[k["status"]] = by_status.get(k["status"], 0) + 1
    live = [k for k in kids if k["status"] != "cancelled"]
    allocated = round(sum(float(k["budget_max_usd"] or 0) for k in live), 6)
    spent = round(sum(float(k["cost_usd"] or 0) for k in kids), 6)
    budget = float(root["budget_max_usd"] or 0)
    cap = max_children()
    return ok_response(request, {
        "parent": {k: root[k] for k in ("id", "title", "task_type", "status", "budget_max_usd", "cost_usd", "created_at")},
        "children": kids,
        "rollup": {
            "child_count": len(live), "child_cap": cap, "slots_left": max(0, cap - len(live)), "by_status": by_status,
            "budget_usd": budget, "allocated_usd": allocated, "unallocated_usd": round(max(0.0, budget - allocated), 6),
            "spent_usd": spent, "over_budget": spent > budget + 1e-9,
        },
    })


@router.post("/api/v1/tasks/{task_id}/handoff", summary="Inject a completed task's result into another task's input", tags=["Tasks"])
def handoff_task_result(
    request: Request,
    task_id: str,
    body: HandoffRequest,
    ctx: TenantContext = Depends(require_perm("task:write")),
):
    to_id = require_uuid(task_id, "task_id")
    from_id = require_uuid(body.from_task_id, "from_task_id")
    if to_id == from_id:
        raise ApiError(422, "VALIDATION_ERROR", "A task cannot hand off to itself")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        target = _get_task(conn, to_id, ctx.tenant_id, lock=True)
        source = _get_task(conn, from_id, ctx.tenant_id)
        if str(source["project_id"]) != str(target["project_id"]):
            raise ApiError(409, "CONFLICT", "Handoff is only allowed within one project")
        if source["status"] != "completed":
            raise ApiError(409, "CONFLICT", f"Source task is {source['status']}; only a completed result can be handed off")
        if target["status"] not in HANDOFF_OPEN_STATUSES:
            raise ApiError(409, "CONFLICT", f"Target task is {target['status']}; handoff needs a pending or blocked task")
        try:
            tinput = json.loads(target["input"]) if isinstance(target["input"], str) else dict(target["input"] or {})
        except (ValueError, TypeError):
            tinput = {}
        handoffs = tinput.get("handoff") if isinstance(tinput.get("handoff"), list) else []
        if len(handoffs) >= HANDOFF_MAX_PER_TASK:
            raise ApiError(409, "HANDOFF_CAP_REACHED", f"A task can receive at most {HANDOFF_MAX_PER_TASK} handoffs")
        if any(h.get("from_task_id") == from_id for h in handoffs):
            raise ApiError(409, "CONFLICT", "This result was already handed off to the task")
        full = _result_text(source["result"])
        if not full.strip():
            raise ApiError(409, "CONFLICT", "Source task has no result to hand off")
        text, truncated = bound_text(full, body.max_chars)
        entry = {"from_task_id": from_id, "from_title": str(source["title"])[:120], "text": text, "truncated": truncated,
                 "original_chars": len(full), "untrusted": True, "at": utc_now()}
        tinput["handoff"] = [*handoffs, entry]
        encoded = json.dumps(tinput, ensure_ascii=False)
        if len(encoded) > INPUT_MAX_CHARS:
            raise ApiError(409, "CONFLICT", "Handoff would push the task input over 64 KB")
        conn.execute("UPDATE tasks SET input = ?, updated_at = ? WHERE id = ? AND tenant_id = ?", (encoded, utc_now(), to_id, ctx.tenant_id))
        record_audit_event(
            conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="task.handoff",
            resource_type="task", resource_id=to_id, outcome="success", correlation_id=ctx.correlation_id, trace_id=ctx.trace_id,
            metadata={"from_task_id": from_id, "chars": len(text), "original_chars": len(full), "truncated": truncated},
        )
    return ok_response(request, {"task_id": to_id, "from_task_id": from_id, "chars": len(text), "original_chars": len(full), "truncated": truncated, "handoff_count": len(handoffs) + 1})


def register_task_tree_routes(app) -> None:
    """Mount the routes directly on the app (plain APIRoute entries, as every other route in main.py)."""
    for r in router.routes:
        app.add_api_route(r.path, r.endpoint, methods=list(r.methods), status_code=r.status_code, summary=r.summary, tags=r.tags)
