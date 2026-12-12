"""Agent routes: definitions, presets, instances and the specialized catalog.

Extracted from main.py 2026-12-06 (route-group split, audit item 8). Handlers
unchanged; deps come from the shared modules, not from main.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from fastapi import Depends, Header, Query, Request

from app.agent_registry import check_evaluation_gate
from app.analytics import capture_event
from app.db import db_session
from app.deps import ApiError, TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import (
    _decode_ts_cursor,
    _encode_ts_cursor,
    dump_model,
    enqueue_outbox_event,
    get_idempotency_record,
    hash_payload,
    record_audit_event,
    require_uuid,
    save_idempotency_record,
    utc_now,
)
from app.services.agent_presets import PresetCloneRequest, list_presets, preset_default_name, preset_definition_fields
from contracts import (
    AgentDefinitionApproveRequest,
    AgentDefinitionCreateRequest,
    AgentInstanceCreateRequest,
    AgentInstanceStopRequest,
)
from domain import AgentState, validate_agent_transition
from worker.agents import AGENT_CATALOG


def register_agents(app) -> None:
    app.get("/api/v1/agents/definitions", summary="List agent definitions", tags=["Agents"])(_list_agent_definitions)
    app.post("/api/v1/agents/definitions", status_code=201, summary="Create agent definition", tags=["Agents"])(_create_agent_definition)
    app.get("/api/v1/agents/presets", summary="List agent role presets", tags=["Agents"])(_list_agent_presets)
    app.post("/api/v1/agents/presets/{role}/clone", status_code=201, summary="Clone a role preset into a draft agent definition", tags=["Agents"])(_clone_agent_preset)
    app.post("/api/v1/agents/definitions/{definition_id}/approve", summary="Approve agent definition", tags=["Agents"])(_approve_agent_definition)
    app.post("/api/v1/agents/instances", status_code=202, summary="Launch agent instance", tags=["Agents"])(_create_agent_instance)
    app.post("/api/v1/agents/instances/{instance_id}/stop", status_code=202, summary="Stop agent instance", tags=["Agents"])(_stop_agent_instance)
    app.get("/api/v1/agents/instances", summary="List agent instances", tags=["Agents"])(_list_agent_instances)
    app.get("/api/v1/agents/catalog", summary="List specialized agents catalog", tags=["Agents"])(_list_specialized_agents)


def _list_agent_definitions(
    request: Request,
    project_id: str | None = None,
    status: str | None = None,
    cursor: str | None = None,
    limit: int = Query(default=25, ge=1, le=100),
    ctx: TenantContext = Depends(require_perm("agent:read")),
):
    if project_id:
        project_id = require_uuid(project_id, "project_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        query = "SELECT * FROM agent_definitions WHERE tenant_id = ?"
        params: list[Any] = [ctx.tenant_id]
        if project_id:
            query += " AND project_id = ?"
            params.append(project_id)
        if status:
            query += " AND status = ?"
            params.append(status)
        if cursor:
            query += " AND created_at < ?"
            params.append(cursor)
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit + 1)
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    next_cursor = str(rows[limit - 1]["created_at"]) if len(rows) > limit else None
    return ok_response(request, {"items": rows[:limit], "next_cursor": next_cursor})


def _create_agent_definition(
    request: Request,
    body: AgentDefinitionCreateRequest,
    ctx: TenantContext = Depends(require_perm("agent:write")),
):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        project_id = require_uuid(body.project_id, "project_id")
        proj = conn.execute("SELECT id FROM projects WHERE id = ? AND tenant_id = ?", (project_id, ctx.tenant_id)).fetchone()
        if not proj:
            raise ApiError(404, "NOT_FOUND", "Project not found")

        max_ver_row = conn.execute(
            "SELECT COALESCE(MAX(version), 0) AS max_ver FROM agent_definitions WHERE tenant_id = ? AND project_id = ? AND key = ?",
            (ctx.tenant_id, body.project_id, body.key),
        ).fetchone()
        version = int(max_ver_row["max_ver"]) + 1
        def_id = str(uuid4())
        now = utc_now()
        conn.execute(
            """
            INSERT INTO agent_definitions
                (id, tenant_id, project_id, key, name, version, status, profile, capabilities, policies, max_autonomy_level, created_by, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 'draft', ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                def_id,
                ctx.tenant_id,
                body.project_id,
                body.key,
                body.name,
                version,
                json.dumps(body.profile, ensure_ascii=False),
                json.dumps(body.capabilities, ensure_ascii=False),
                json.dumps(body.policies, ensure_ascii=False),
                body.max_autonomy_level,
                ctx.user_id,
                now,
                now,
            ),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="agent_definition.created",
            resource_type="agent_definition",
            resource_id=def_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(
        request,
        {
            "id": def_id,
            "project_id": body.project_id,
            "key": body.key,
            "name": body.name,
            "version": version,
            "status": "draft",
            "max_autonomy_level": body.max_autonomy_level,
            "created_at": now,
        },
        status_code=201,
    )


def _list_agent_presets(request: Request, ctx: TenantContext = Depends(require_perm("agent:read"))):
    return ok_response(request, {"items": list_presets()})


def _clone_agent_preset(
    request: Request,
    role: str,
    body: PresetCloneRequest,
    ctx: TenantContext = Depends(require_perm("agent:write")),
):
    fields = preset_definition_fields(role)
    if fields is None:
        raise ApiError(404, "NOT_FOUND", "Agent preset not found")
    create_req = AgentDefinitionCreateRequest(
        project_id=body.project_id,
        key=body.key or f"preset-{role}",
        name=body.name or preset_default_name(role),
        **fields,
    )
    return _create_agent_definition(request, create_req, ctx)


def _approve_agent_definition(
    request: Request,
    definition_id: str,
    body: AgentDefinitionApproveRequest,
    if_match: str | None = Header(default=None, alias="If-Match"),
    ctx: TenantContext = Depends(require_perm("agent:approve")),
):
    definition_id = require_uuid(definition_id, "definition_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        defn = conn.execute(
            "SELECT * FROM agent_definitions WHERE id = ? AND tenant_id = ?",
            (definition_id, ctx.tenant_id),
        ).fetchone()
        if not defn:
            raise ApiError(404, "NOT_FOUND", "Agent definition not found")

        expected_version = int(if_match.strip('"')) if if_match and if_match.strip('"').isdigit() else body.version
        if defn["version"] != expected_version or defn["version"] != body.version:
            raise ApiError(409, "CONFLICT", "Agent definition version conflict")
        check_evaluation_gate(conn, defn)

        now = utc_now()
        conn.execute(
            """
            UPDATE agent_definitions
            SET status = 'approved', approved_by = ?, approved_at = ?, review_note = ?, updated_at = ?
            WHERE id = ? AND tenant_id = ?
            """,
            (ctx.user_id, now, body.review_note, now, definition_id, ctx.tenant_id),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="agent_definition.approved",
            resource_type="agent_definition",
            resource_id=definition_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": definition_id, "status": "approved", "version": defn["version"], "approved_at": now})


def _create_agent_instance(
    request: Request,
    body: AgentInstanceCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=200),
    ctx: TenantContext = Depends(require_perm("agent:write")),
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

        defn = conn.execute(
            "SELECT * FROM agent_definitions WHERE id = ? AND tenant_id = ?",
            (body.definition_id, ctx.tenant_id),
        ).fetchone()
        if not defn:
            raise ApiError(404, "NOT_FOUND", "Agent definition not found")
        if defn["status"] != "approved":
            raise ApiError(409, "CONFLICT", "Agent definition must be approved before launching an instance")
        if body.autonomy_level > defn["max_autonomy_level"]:
            raise ApiError(403, "POLICY_DENIED", "Instance autonomy_level cannot exceed definition max_autonomy_level")

        instance_id = str(uuid4())
        operation_id = str(uuid4())
        now = utc_now()
        conn.execute(
            """
            INSERT INTO agent_instances
                (id, tenant_id, project_id, definition_id, definition_version, state, autonomy_level, config, last_heartbeat_at, operation_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?, ?, ?)
            """,
            (
                instance_id,
                ctx.tenant_id,
                defn["project_id"],
                defn["id"],
                defn["version"],
                body.autonomy_level,
                json.dumps(body.config, ensure_ascii=False),
                now,
                operation_id,
                now,
                now,
            ),
        )
        enqueue_outbox_event(
            conn,
            tenant_id=ctx.tenant_id,
            source="ai.agents",
            event_type="agent.state_changed.v1",
            aggregate_type="agent_instance",
            aggregate_id=instance_id,
            correlation_id=ctx.correlation_id,
            data={"instance_id": instance_id, "from": "created", "to": "queued"},
        )
        result = {"id": instance_id, "state": "queued", "operation_id": operation_id, "created_at": now}
        if idempotency_key:
            save_idempotency_record(
                conn,
                tenant_id=ctx.tenant_id,
                idempotency_key=idempotency_key,
                method="POST",
                path="/api/v1/agents/instances",
                request_hash=req_hash,
                response_status=202,
                response_body=result,
            )
    capture_event("agent_instance_created", ctx.user_id, {"state": "queued"})
    return ok_response(request, result, status_code=202)


def _stop_agent_instance(
    request: Request,
    instance_id: str,
    body: AgentInstanceStopRequest,
    ctx: TenantContext = Depends(require_perm("agent:write")),
):
    instance_id = require_uuid(instance_id, "instance_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        inst = conn.execute(
            "SELECT * FROM agent_instances WHERE id = ? AND tenant_id = ?",
            (instance_id, ctx.tenant_id),
        ).fetchone()
        if not inst:
            raise ApiError(404, "NOT_FOUND", "Agent instance not found")

        current_state = AgentState(inst["state"])
        target_state = AgentState.STOPPING if current_state in {AgentState.RUNNING, AgentState.WAITING, AgentState.DEGRADED} else AgentState.STOPPED
        if current_state != target_state and not validate_agent_transition(current_state, target_state):
            raise ApiError(409, "CONFLICT", f"Cannot transition agent from {current_state.value} to {target_state.value}")

        now = utc_now()
        op_id = str(uuid4())
        conn.execute(
            "UPDATE agent_instances SET state = ?, operation_id = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (target_state.value, op_id, now, instance_id, ctx.tenant_id),
        )
        enqueue_outbox_event(
            conn,
            tenant_id=ctx.tenant_id,
            source="ai.agents",
            event_type="agent.state_changed.v1",
            aggregate_type="agent_instance",
            aggregate_id=instance_id,
            correlation_id=ctx.correlation_id,
            data={"instance_id": instance_id, "from": current_state.value, "to": target_state.value, "graceful": body.graceful},
        )
    return ok_response(request, {"id": instance_id, "state": target_state.value, "operation_id": op_id}, status_code=202)


def _list_agent_instances(
    request: Request,
    project_id: str | None = None,
    state: str | None = None,
    cursor: str | None = None,
    limit: int = Query(default=25, ge=1, le=100),
    ctx: TenantContext = Depends(require_perm("agent:read")),
):
    if project_id:
        project_id = require_uuid(project_id, "project_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        query = "SELECT * FROM agent_instances WHERE tenant_id = ?"
        params: list[Any] = [ctx.tenant_id]
        if project_id:
            query += " AND project_id = ?"
            params.append(project_id)
        if state:
            query += " AND state = ?"
            params.append(state)
        if cursor:
            # Composite "<created_at>|<id>" cursor so rows sharing a timestamp are not
            # skipped. A bare timestamp (older clients) still works.
            c_ts, _, c_id = _decode_ts_cursor(cursor).partition("|")
            if c_id:
                query += " AND (created_at < ? OR (created_at = ? AND id < ?))"
                params.extend([c_ts, c_ts, c_id])
            else:
                query += " AND created_at < ?"
                params.append(c_ts)
        query += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(limit + 1)
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    next_cursor = _encode_ts_cursor(rows[limit - 1]["created_at"], rows[limit - 1]["id"]) if len(rows) > limit else None
    return ok_response(request, {"items": rows[:limit], "next_cursor": next_cursor})


def _list_specialized_agents(request: Request, ctx: TenantContext = Depends(require_perm("agent:read"))):
    return ok_response(request, {"items": [spec.to_dict() for spec in AGENT_CATALOG.values()]})


