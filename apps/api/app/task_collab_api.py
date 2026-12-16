"""Wave 7 task collaboration: P06 task comments + P07 task timeline.

P06: comments on tasks, scoped to the caller's tenant. Comments are created
and deleted, never edited in place (matching the task_templates rule), so the
record stays trustworthy. Deleting is limited to the comment's author.

P07: a task's cancel reason was already stored (TaskCancelRequest.reason ->
tasks.error_detail + audit metadata). This module adds the read side the UI
asked for: a timeline of the task's audit events, so the cancel reason shows
up in the task view instead of only in the audit log.
"""
from __future__ import annotations

import json
from uuid import uuid4

from fastapi import Depends, FastAPI, Query, Request
from pydantic import BaseModel, Field

from app.db import db_session
from app.deps import TenantContext, require_perm
from app.envelope import ok_response
from app.deps import ApiError
from app.helpers import record_audit_event, require_uuid, utc_now

MAX_BODY = 2000
MAX_LIMIT = 200


class TaskCommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=MAX_BODY)


def register_task_collab(app: FastAPI) -> None:
    @app.get("/api/v1/tasks/{task_id}/comments", summary="List task comments (P06)", tags=["Tasks"])
    def list_comments(
        request: Request,
        task_id: str,
        limit: int = Query(default=50, ge=1, le=MAX_LIMIT),
        ctx: TenantContext = Depends(require_perm("task:read")),
    ):
        task_id = require_uuid(task_id, "task_id")
        with db_session(tenant_id=ctx.tenant_id) as conn:
            task = conn.execute("SELECT id FROM tasks WHERE id = ? AND tenant_id = ?", (task_id, ctx.tenant_id)).fetchone()
            if task is None:
                raise ApiError(404, "NOT_FOUND", "Task not found")
            rows = conn.execute(
                """SELECT c.id, c.body, c.created_at, c.author_id, u.display_name AS author_name
                   FROM task_comments c JOIN users u ON u.id = c.author_id
                   WHERE c.tenant_id = ? AND c.task_id = ? ORDER BY c.created_at ASC, c.id ASC LIMIT ?""",
                (ctx.tenant_id, task_id, limit),
            ).fetchall()
        items = [{"id": str(r["id"]), "body": str(r["body"]), "author_id": str(r["author_id"]), "author_name": str(r["author_name"]), "created_at": str(r["created_at"])} for r in rows]
        return ok_response(request, {"items": items})

    @app.post("/api/v1/tasks/{task_id}/comments", summary="Add a task comment (P06)", tags=["Tasks"], status_code=201)
    def create_comment(
        request: Request,
        task_id: str,
        payload: TaskCommentCreate,
        ctx: TenantContext = Depends(require_perm("task:write")),
    ):
        task_id = require_uuid(task_id, "task_id")
        body = payload.body.strip()
        if not body:
            raise ApiError(400, "VALIDATION_ERROR", "Comment body must not be blank")
        comment_id = str(uuid4())
        now = utc_now()
        with db_session(tenant_id=ctx.tenant_id) as conn:
            task = conn.execute("SELECT id FROM tasks WHERE id = ? AND tenant_id = ?", (task_id, ctx.tenant_id)).fetchone()
            if task is None:
                raise ApiError(404, "NOT_FOUND", "Task not found")
            conn.execute(
                "INSERT INTO task_comments (id, tenant_id, task_id, author_id, body, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (comment_id, ctx.tenant_id, task_id, ctx.user_id, body, now),
            )
            record_audit_event(
                conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="task_comment.created",
                resource_type="task", resource_id=task_id, outcome="success",
                correlation_id=ctx.correlation_id, trace_id=ctx.trace_id, metadata={"comment_id": comment_id},
            )
        return ok_response(request, {"id": comment_id, "task_id": task_id, "body": body, "author_id": ctx.user_id, "created_at": now}, status_code=201)

    @app.delete("/api/v1/tasks/{task_id}/comments/{comment_id}", summary="Delete own task comment (P06)", tags=["Tasks"])
    def delete_comment(
        request: Request,
        task_id: str,
        comment_id: str,
        ctx: TenantContext = Depends(require_perm("task:write")),
    ):
        task_id = require_uuid(task_id, "task_id")
        comment_id = require_uuid(comment_id, "comment_id")
        with db_session(tenant_id=ctx.tenant_id) as conn:
            row = conn.execute(
                "SELECT id, author_id FROM task_comments WHERE id = ? AND task_id = ? AND tenant_id = ?",
                (comment_id, task_id, ctx.tenant_id),
            ).fetchone()
            if row is None:
                raise ApiError(404, "NOT_FOUND", "Comment not found")
            if str(row["author_id"]) != ctx.user_id:
                raise ApiError(403, "POLICY_DENIED", "Only the comment author can delete it")
            conn.execute("DELETE FROM task_comments WHERE id = ? AND tenant_id = ?", (comment_id, ctx.tenant_id))
            record_audit_event(
                conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="task_comment.deleted",
                resource_type="task", resource_id=task_id, outcome="success",
                correlation_id=ctx.correlation_id, trace_id=ctx.trace_id, metadata={"comment_id": comment_id},
            )
        return ok_response(request, {"id": comment_id, "deleted": True})

    @app.get("/api/v1/tasks/{task_id}/timeline", summary="Task event timeline incl. cancel reason (P07)", tags=["Tasks"])
    def task_timeline(
        request: Request,
        task_id: str,
        limit: int = Query(default=50, ge=1, le=MAX_LIMIT),
        ctx: TenantContext = Depends(require_perm("task:read")),
    ):
        task_id = require_uuid(task_id, "task_id")
        with db_session(tenant_id=ctx.tenant_id) as conn:
            task = conn.execute("SELECT status, error_detail FROM tasks WHERE id = ? AND tenant_id = ?", (task_id, ctx.tenant_id)).fetchone()
            if task is None:
                raise ApiError(404, "NOT_FOUND", "Task not found")
            rows = conn.execute(
                """SELECT action, actor_type, outcome, metadata, occurred_at
                   FROM audit_events WHERE tenant_id = ? AND resource_type = 'task' AND resource_id = ?
                   ORDER BY occurred_at DESC, id DESC LIMIT ?""",
                (ctx.tenant_id, task_id, limit),
            ).fetchall()
        events = []
        for r in rows:
            meta = r["metadata"]
            if isinstance(meta, str):
                try:
                    meta = json.loads(meta)
                except ValueError:
                    meta = {}
            events.append({
                "action": str(r["action"]),
                "actor_type": str(r["actor_type"]),
                "outcome": str(r["outcome"]),
                "reason": (meta or {}).get("reason"),
                "occurred_at": str(r["occurred_at"]),
            })
        cancel_reason = None
        error_detail = task["error_detail"]
        if error_detail:
            if isinstance(error_detail, str):
                try:
                    error_detail = json.loads(error_detail)
                except ValueError:
                    error_detail = {}
            cancel_reason = error_detail.get("reason")
        return ok_response(request, {"task_id": task_id, "status": str(task["status"]), "cancel_reason": cancel_reason, "events": events})
