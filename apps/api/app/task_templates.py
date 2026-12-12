"""P05: task templates (save and reuse a task input). Kept out of main.py on purpose.

GET    /api/v1/task-templates        list the tenant's templates (newest first)
POST   /api/v1/task-templates        save a template (name unique per tenant, max 50 per tenant)
DELETE /api/v1/task-templates/{id}   delete one
"Use template" is client-side: the web form prefills POST /tasks from a listed template.
"""
from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel, Field, field_validator

from app.db import db_session, utc_now
from app.deps import ApiError, TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import record_audit_event, require_uuid

MAX_TEMPLATES_PER_TENANT = 50


class TaskTemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=300)
    task_type: str = Field(default="general", min_length=1, max_length=64)
    priority: int = Field(default=3, ge=1, le=5)
    input: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name", "title")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v

    @field_validator("input")
    @classmethod
    def _input_bounded(cls, v: dict[str, Any]) -> dict[str, Any]:
        if len(json.dumps(v, ensure_ascii=False, default=str)) > 65536:
            raise ValueError("input payload too large (max 64 KB serialized)")
        return v


def _row(r: Any) -> dict[str, Any]:
    try:
        inp = json.loads(r["input"] or "{}")
    except (TypeError, ValueError):
        inp = {}
    return {
        "id": str(r["id"]),
        "name": r["name"],
        "title": r["title"],
        "task_type": r["task_type"],
        "priority": int(r["priority"]),
        "input": inp if isinstance(inp, dict) else {},
        "created_at": r["created_at"],
    }


def list_templates(request: Request, ctx: TenantContext = Depends(require_perm("task:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = conn.execute(
            "SELECT * FROM task_templates WHERE tenant_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
            (ctx.tenant_id, MAX_TEMPLATES_PER_TENANT),
        ).fetchall()
    return ok_response(request, {"items": [_row(r) for r in rows], "max": MAX_TEMPLATES_PER_TENANT})


def create_template(request: Request, body: TaskTemplateCreate, ctx: TenantContext = Depends(require_perm("task:write"))):
    tid = str(uuid4())
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        count = conn.execute("SELECT COUNT(*) AS n FROM task_templates WHERE tenant_id = ?", (ctx.tenant_id,)).fetchone()["n"]
        if int(count) >= MAX_TEMPLATES_PER_TENANT:
            raise ApiError(409, "CONFLICT", f"Template limit reached ({MAX_TEMPLATES_PER_TENANT})")
        dup = conn.execute("SELECT id FROM task_templates WHERE tenant_id = ? AND name = ?", (ctx.tenant_id, body.name)).fetchone()
        if dup:
            raise ApiError(409, "CONFLICT", "A template with this name already exists")
        conn.execute(
            "INSERT INTO task_templates (id, tenant_id, created_by, name, title, task_type, priority, input, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (tid, ctx.tenant_id, ctx.user_id, body.name, body.title, body.task_type, body.priority, json.dumps(body.input, ensure_ascii=False), now),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="task_template.created",
            resource_type="task_template",
            resource_id=tid,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
        row = conn.execute("SELECT * FROM task_templates WHERE id = ? AND tenant_id = ?", (tid, ctx.tenant_id)).fetchone()
    return ok_response(request, _row(row), status_code=201)


def delete_template(request: Request, template_id: str, ctx: TenantContext = Depends(require_perm("task:write"))):
    template_id = require_uuid(template_id, "template_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT id FROM task_templates WHERE id = ? AND tenant_id = ?", (template_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Template not found")
        conn.execute("DELETE FROM task_templates WHERE id = ? AND tenant_id = ?", (template_id, ctx.tenant_id))
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="task_template.deleted",
            resource_type="task_template",
            resource_id=template_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": template_id, "deleted": True})


def register_task_templates(app: FastAPI) -> None:
    app.get("/api/v1/task-templates", summary="List task templates", tags=["Tasks"])(list_templates)
    app.post("/api/v1/task-templates", status_code=201, summary="Save a task template", tags=["Tasks"])(create_template)
    app.delete("/api/v1/task-templates/{template_id}", summary="Delete a task template", tags=["Tasks"])(delete_template)
