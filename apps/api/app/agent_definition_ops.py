"""P15: clone and disable/enable agent definitions. Kept out of main.py on purpose.

Disable uses status 'deprecated' because the Postgres CHECK allows only draft/approved/deprecated/archived
(SQLite does not enforce it, so a new value would pass tests and fail in production). A deprecated
definition cannot launch instances (create_agent_instance requires 'approved'); already running
instances are NOT touched. Enable restores 'approved' when the definition was approved before, else 'draft'.
A clone is always a new draft: approval is never copied.
"""
from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel, Field

from app.db import db_session, utc_now
from app.deps import ApiError, TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import record_audit_event, require_uuid
from uuid import uuid4


class CloneBody(BaseModel):
    key: str | None = Field(default=None, min_length=2, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=200)


def _load(conn: Any, tenant_id: str, definition_id: str):
    row = conn.execute("SELECT * FROM agent_definitions WHERE id = ? AND tenant_id = ?", (definition_id, tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "NOT_FOUND", "Agent definition not found")
    return row


def clone_definition(request: Request, definition_id: str, body: CloneBody | None = None, ctx: TenantContext = Depends(require_perm("agent:write"))):
    definition_id = require_uuid(definition_id, "definition_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        src = _load(conn, ctx.tenant_id, definition_id)
        body = body or CloneBody()
        key = body.key or f"{src['key']}-copy"[:64]
        name = body.name or f"{src['name']} (copy)"[:200]
        ver = int(
            conn.execute(
                "SELECT COALESCE(MAX(version), 0) AS v FROM agent_definitions WHERE tenant_id = ? AND project_id = ? AND key = ?",
                (ctx.tenant_id, str(src["project_id"]), key),
            ).fetchone()["v"]
        ) + 1
        new_id = str(uuid4())
        now = utc_now()
        # profile/capabilities/policies are JSONB on Postgres (already parsed): re-serialize before binding.
        from app.helpers import json_param

        conn.execute(
            """
            INSERT INTO agent_definitions
                (id, tenant_id, project_id, key, name, version, status, profile, capabilities, policies, max_autonomy_level, created_by, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 'draft', ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                new_id, ctx.tenant_id, str(src["project_id"]), key, name, ver,
                json_param(src["profile"]), json_param(src["capabilities"]), json_param(src["policies"]),
                int(src["max_autonomy_level"]), ctx.user_id, now, now,
            ),
        )
        record_audit_event(
            conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="agent_definition.cloned",
            resource_type="agent_definition", resource_id=new_id, outcome="success",
            correlation_id=ctx.correlation_id, trace_id=ctx.trace_id, metadata={"source_id": definition_id},
        )
    return ok_response(
        request,
        {"id": new_id, "source_id": definition_id, "key": key, "name": name, "version": ver, "status": "draft", "created_at": now},
        status_code=201,
    )


def disable_definition(request: Request, definition_id: str, ctx: TenantContext = Depends(require_perm("agent:write"))):
    definition_id = require_uuid(definition_id, "definition_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = _load(conn, ctx.tenant_id, definition_id)
        if row["status"] == "deprecated":
            return ok_response(request, {"id": definition_id, "status": "deprecated", "changed": False})
        if row["status"] == "archived":
            raise ApiError(409, "CONFLICT", "Archived definitions cannot be disabled")
        conn.execute("UPDATE agent_definitions SET status = 'deprecated', updated_at = ? WHERE id = ? AND tenant_id = ?", (utc_now(), definition_id, ctx.tenant_id))
        record_audit_event(
            conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="agent_definition.disabled",
            resource_type="agent_definition", resource_id=definition_id, outcome="success",
            correlation_id=ctx.correlation_id, trace_id=ctx.trace_id, metadata={"previous_status": str(row["status"])},
        )
    return ok_response(request, {"id": definition_id, "status": "deprecated", "changed": True})


def enable_definition(request: Request, definition_id: str, ctx: TenantContext = Depends(require_perm("agent:approve"))):
    definition_id = require_uuid(definition_id, "definition_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = _load(conn, ctx.tenant_id, definition_id)
        if row["status"] != "deprecated":
            raise ApiError(409, "CONFLICT", "Only a disabled definition can be enabled")
        new_status = "approved" if row["approved_at"] else "draft"
        conn.execute("UPDATE agent_definitions SET status = ?, updated_at = ? WHERE id = ? AND tenant_id = ?", (new_status, utc_now(), definition_id, ctx.tenant_id))
        record_audit_event(
            conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="agent_definition.enabled",
            resource_type="agent_definition", resource_id=definition_id, outcome="success",
            correlation_id=ctx.correlation_id, trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": definition_id, "status": new_status})


def register_agent_definition_ops(app: FastAPI) -> None:
    app.post("/api/v1/agents/definitions/{definition_id}/clone", status_code=201, summary="Clone an agent definition into a new draft", tags=["Agents"])(clone_definition)
    app.post("/api/v1/agents/definitions/{definition_id}/disable", summary="Disable an agent definition", tags=["Agents"])(disable_definition)
    app.post("/api/v1/agents/definitions/{definition_id}/enable", summary="Enable a disabled agent definition", tags=["Agents"])(enable_definition)
