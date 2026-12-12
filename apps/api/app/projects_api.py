"""Project routes: /api/v1/projects CRUD.

Extracted from main.py 2026-12-06 (route-group split, audit item 8). Handlers
unchanged; deps come from the shared modules, not from main.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from fastapi import Depends, Header, Query, Request

from app.db import db_session
from app.deps import ApiError, TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import (
    _decode_ts_cursor,
    _encode_ts_cursor,
    dump_model,
    get_idempotency_record,
    hash_payload,
    record_audit_event,
    require_uuid,
    save_idempotency_record,
    utc_now,
)
from contracts import ProjectCreateRequest, ProjectUpdateRequest


def register_projects(app) -> None:
    app.get("/api/v1/projects", summary="List projects", tags=["Projects"])(_list_projects)
    app.post("/api/v1/projects", status_code=201, summary="Create project", tags=["Projects"])(_create_project)
    app.get("/api/v1/projects/{project_id}", summary="Get project", tags=["Projects"])(_get_project)
    app.patch("/api/v1/projects/{project_id}", summary="Update project", tags=["Projects"])(_update_project)
    app.delete("/api/v1/projects/{project_id}", summary="Soft-delete project", tags=["Projects"])(_delete_project)


def _list_projects(
    request: Request,
    cursor: str | None = None,
    limit: int = Query(default=25, ge=1, le=100),
    status: str | None = None,
    sort_order: str = Query(default="desc", pattern=r"^(asc|desc)$"),
    ctx: TenantContext = Depends(require_perm("project:read")),
):
    op = "<" if sort_order == "desc" else ">"
    order = "DESC" if sort_order == "desc" else "ASC"
    with db_session(tenant_id=ctx.tenant_id) as conn:
        query = "SELECT * FROM projects WHERE tenant_id = ? AND status != 'deleted'"
        params: list[Any] = [ctx.tenant_id]
        if status:
            query += " AND status = ?"
            params.append(status)
        if cursor:
            # Composite "<created_at>|<id>" cursor so rows sharing a timestamp are not
            # skipped. A bare timestamp (older clients) still works.
            c_ts, _, c_id = _decode_ts_cursor(cursor).partition("|")
            if c_id:
                query += f" AND (created_at {op} ? OR (created_at = ? AND id {op} ?))"
                params.extend([c_ts, c_ts, c_id])
            else:
                query += f" AND created_at {op} ?"
                params.append(c_ts)
        query += f" ORDER BY created_at {order}, id {order} LIMIT ?"
        params.append(limit + 1)
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]

    next_cursor = _encode_ts_cursor(rows[limit - 1]["created_at"], rows[limit - 1]["id"]) if len(rows) > limit else None
    return ok_response(request, {"items": rows[:limit], "next_cursor": next_cursor})


def _create_project(
    request: Request,
    body: ProjectCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=200),
    ctx: TenantContext = Depends(require_perm("project:write")),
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

        dup = conn.execute("SELECT id FROM projects WHERE tenant_id = ? AND key = ?", (ctx.tenant_id, body.key)).fetchone()
        if dup:
            raise ApiError(409, "CONFLICT", "Project key already exists")

        project_id = str(uuid4())
        now = utc_now()
        conn.execute(
            """
            INSERT INTO projects (id, tenant_id, owner_id, key, name, description, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 'active', ?, ?)
            """,
            (project_id, ctx.tenant_id, ctx.user_id, body.key, body.name, body.description, now, now),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="project.created",
            resource_type="project",
            resource_id=project_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
        result = {
            "id": project_id,
            "tenant_id": ctx.tenant_id,
            "owner_id": ctx.user_id,
            "key": body.key,
            "name": body.name,
            "description": body.description,
            "status": "active",
            "created_at": now,
        }
        if idempotency_key:
            save_idempotency_record(
                conn,
                tenant_id=ctx.tenant_id,
                idempotency_key=idempotency_key,
                method="POST",
                path="/api/v1/projects",
                request_hash=req_hash,
                response_status=201,
                response_body=result,
            )
    return ok_response(request, result, status_code=201)


def _get_project(request: Request, project_id: str, ctx: TenantContext = Depends(require_perm("project:read"))):
    project_id = require_uuid(project_id, "project_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute(
            "SELECT * FROM projects WHERE id = ? AND tenant_id = ? AND status != 'deleted'",
            (project_id, ctx.tenant_id),
        ).fetchone()
    if not row:
        raise ApiError(404, "NOT_FOUND", "Project not found")
    return ok_response(request, dict(row))


def _update_project(
    request: Request,
    project_id: str,
    body: ProjectUpdateRequest,
    ctx: TenantContext = Depends(require_perm("project:write")),
):
    project_id = require_uuid(project_id, "project_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute(
            "SELECT * FROM projects WHERE id = ? AND tenant_id = ? AND status != 'deleted'",
            (project_id, ctx.tenant_id),
        ).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Project not found")
        now = utc_now()
        name = body.name if body.name is not None else row["name"]
        desc = body.description if body.description is not None else row["description"]
        status = body.status if body.status is not None else row["status"]
        conn.execute(
            "UPDATE projects SET name = ?, description = ?, status = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (name, desc, status, now, project_id, ctx.tenant_id),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="project.updated",
            resource_type="project",
            resource_id=project_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": project_id, "name": name, "description": desc, "status": status, "updated_at": now})


def _delete_project(request: Request, project_id: str, ctx: TenantContext = Depends(require_perm("project:write"))):
    project_id = require_uuid(project_id, "project_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute(
            "SELECT id FROM projects WHERE id = ? AND tenant_id = ? AND status != 'deleted'",
            (project_id, ctx.tenant_id),
        ).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Project not found")
        now = utc_now()
        conn.execute(
            "UPDATE projects SET status = 'deleted', updated_at = ? WHERE id = ? AND tenant_id = ?",
            (now, project_id, ctx.tenant_id),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="project.deleted",
            resource_type="project",
            resource_id=project_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": project_id, "status": "deleted"})


