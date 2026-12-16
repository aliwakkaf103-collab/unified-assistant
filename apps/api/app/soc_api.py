"""SOC group: defensive security monitoring - assets, events, rules, incidents, responses.

Extracted from main.py (main.py split, slice 17). Handlers are private; register_soc()
attaches them to the app. Dependencies come from app.* and worker.* modules, never from
main (circular import).
"""
from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from fastapi import Depends, Request

from app.db import db_session
from app.deps import ApiError, require_perm
from app.envelope import ok_response
from app.helpers import hash_payload, record_audit_event, require_uuid, utc_after, utc_now
from app.observability import metrics
from app.tool_risk import RISK_LEVEL_FOR_CLASS, risk_for
from contracts import (
    AuthorizedAssetCreateRequest,
    DetectionRuleCreateRequest,
    IncidentCorrelateRequest,
    IncidentResponseProposeRequest,
    IncidentStatusUpdateRequest,
    SecurityEventIngestRequest,
)
from domain import TenantContext
from worker.soc_agent import AssetAuthorizationError, correlate_incident, ingest_security_event


def register_soc(app) -> None:
    app.get("/api/v1/soc/assets", summary="List authorized security monitoring assets", tags=["SOC"])(_list_soc_assets)
    app.post("/api/v1/soc/assets", status_code=201, summary="Register authorized asset with ownership/authorization proof", tags=["SOC"])(_register_soc_asset)
    app.delete("/api/v1/soc/assets/{asset_id}", summary="Revoke asset monitoring authorization", tags=["SOC"])(_revoke_soc_asset)
    app.get("/api/v1/soc/events", summary="List normalized security events", tags=["SOC"])(_list_soc_events)
    app.post("/api/v1/soc/events", status_code=201, summary="Ingest and normalize security event for authorized asset", tags=["SOC"])(_post_soc_event)
    app.get("/api/v1/soc/rules", summary="List defensive detection rules", tags=["SOC"])(_list_soc_rules)
    app.post("/api/v1/soc/rules", status_code=201, summary="Create versioned detection rule", tags=["SOC"])(_create_soc_rule)
    app.get("/api/v1/soc/incidents", summary="List correlated security incidents", tags=["SOC"])(_list_soc_incidents)
    app.post("/api/v1/soc/incidents", status_code=201, summary="Run SOC Agent correlation on verified asset events", tags=["SOC"])(_create_soc_incident)
    app.patch("/api/v1/soc/incidents/{incident_id}/status", summary="Update security incident lifecycle status", tags=["SOC"])(_update_soc_incident_status)
    app.post("/api/v1/soc/incidents/{incident_id}/propose-response", status_code=201, summary="Propose incident response action gated by human approval", tags=["SOC"])(_propose_soc_response)
    app.post("/api/v1/soc/responses/{response_id}/execute", summary="Execute human-approved incident response action", tags=["SOC"])(_execute_soc_response)


def _list_soc_assets(request: Request, ctx: TenantContext = Depends(require_perm("soc:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM authorized_assets WHERE tenant_id = ? ORDER BY created_at DESC", (ctx.tenant_id,)).fetchall()]
    return ok_response(request, {"items": rows})


def _register_soc_asset(request: Request, body: AuthorizedAssetCreateRequest, ctx: TenantContext = Depends(require_perm("soc:write"))):
    asset_id = str(uuid4())
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        dup = conn.execute(
            "SELECT id FROM authorized_assets WHERE tenant_id = ? AND asset_type = ? AND identifier = ?",
            (ctx.tenant_id, body.asset_type, body.identifier),
        ).fetchone()
        if dup:
            raise ApiError(409, "CONFLICT", "Asset is already registered")
        conn.execute(
            """
            INSERT INTO authorized_assets
                (id, tenant_id, asset_type, identifier, display_name, owner_id, authorization_proof, scope_notes, status, authorized_until, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?)
            """,
            (asset_id, ctx.tenant_id, body.asset_type, body.identifier, body.display_name, ctx.user_id, body.authorization_proof, body.scope_notes, body.authorized_until, now, now),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="soc.asset_registered",
            resource_type="authorized_asset",
            resource_id=asset_id,
            outcome="success",
        )
    return ok_response(request, {"id": asset_id, "identifier": body.identifier, "status": "active", "authorized_until": body.authorized_until}, status_code=201)


def _revoke_soc_asset(request: Request, asset_id: str, ctx: TenantContext = Depends(require_perm("soc:write"))):
    asset_id = require_uuid(asset_id, "asset_id")
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT id FROM authorized_assets WHERE id = ? AND tenant_id = ?", (asset_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Asset not found")
        conn.execute("UPDATE authorized_assets SET status = 'revoked', updated_at = ? WHERE id = ? AND tenant_id = ?", (now, asset_id, ctx.tenant_id))
    return ok_response(request, {"id": asset_id, "status": "revoked"})


def _list_soc_events(request: Request, asset_id: str | None = None, ctx: TenantContext = Depends(require_perm("soc:read"))):
    if asset_id:
        asset_id = require_uuid(asset_id, "asset_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        sql = "SELECT * FROM security_events WHERE tenant_id = ?"
        params: list[Any] = [ctx.tenant_id]
        if asset_id:
            sql += " AND asset_id = ?"
            params.append(asset_id)
        sql += " ORDER BY occurred_at DESC LIMIT 100"
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    return ok_response(request, {"items": rows})


def _post_soc_event(request: Request, body: SecurityEventIngestRequest, ctx: TenantContext = Depends(require_perm("soc:write"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        try:
            ev = ingest_security_event(
                conn,
                tenant_id=ctx.tenant_id,
                asset_id=body.asset_id,
                source=body.source,
                event_type=body.event_type,
                raw_summary=body.raw_summary,
                occurred_at=body.occurred_at,
                user_id=ctx.user_id,
                session_id=body.session_id,
            )
        except AssetAuthorizationError as exc:
            raise ApiError(403, "POLICY_DENIED", str(exc))
    metrics.inc("soc_events_ingested_total")
    return ok_response(request, ev, status_code=201)


def _list_soc_rules(request: Request, ctx: TenantContext = Depends(require_perm("soc:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM detection_rules WHERE tenant_id = ? ORDER BY created_at DESC", (ctx.tenant_id,)).fetchall()]
    return ok_response(request, {"items": rows})


def _create_soc_rule(request: Request, body: DetectionRuleCreateRequest, ctx: TenantContext = Depends(require_perm("soc:write"))):
    rule_id = str(uuid4())
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        ver_row = conn.execute(
            "SELECT COALESCE(MAX(version), 0) AS max_v FROM detection_rules WHERE tenant_id = ? AND rule_key = ?",
            (ctx.tenant_id, body.rule_key),
        ).fetchone()
        version = int(ver_row["max_v"]) + 1
        conn.execute(
            """
            INSERT INTO detection_rules (id, tenant_id, rule_key, name, version, severity, mitre_tactic, mitre_technique, condition_json, enabled, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (rule_id, ctx.tenant_id, body.rule_key, body.name, version, body.severity, body.mitre_tactic, body.mitre_technique, json.dumps(body.condition_json), True if conn.dialect == "postgresql" else 1, now),
        )
    return ok_response(request, {"id": rule_id, "rule_key": body.rule_key, "version": version}, status_code=201)


def _list_soc_incidents(request: Request, ctx: TenantContext = Depends(require_perm("soc:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM security_incidents WHERE tenant_id = ? ORDER BY created_at DESC", (ctx.tenant_id,)).fetchall()]
    return ok_response(request, {"items": rows})


def _create_soc_incident(request: Request, body: IncidentCorrelateRequest, ctx: TenantContext = Depends(require_perm("soc:write"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        try:
            inc = correlate_incident(conn, tenant_id=ctx.tenant_id, asset_id=body.asset_id, title=body.title)
        except AssetAuthorizationError as exc:
            raise ApiError(403, "POLICY_DENIED", str(exc))
        except ValueError as exc:
            raise ApiError(400, "VALIDATION_ERROR", str(exc))
    metrics.inc("soc_incidents_created_total")
    return ok_response(request, inc, status_code=201)


def _update_soc_incident_status(
    request: Request,
    incident_id: str,
    body: IncidentStatusUpdateRequest,
    ctx: TenantContext = Depends(require_perm("soc:write")),
):
    incident_id = require_uuid(incident_id, "incident_id")
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT id FROM security_incidents WHERE id = ? AND tenant_id = ?", (incident_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Incident not found")
        conn.execute("UPDATE security_incidents SET status = ?, updated_at = ? WHERE id = ? AND tenant_id = ?", (body.status, now, incident_id, ctx.tenant_id))
    return ok_response(request, {"id": incident_id, "status": body.status, "updated_at": now})


def _propose_soc_response(
    request: Request,
    incident_id: str,
    body: IncidentResponseProposeRequest,
    ctx: TenantContext = Depends(require_perm("soc:respond")),
):
    incident_id = require_uuid(incident_id, "incident_id")
    now = utc_now()
    resp_id = str(uuid4())
    app_id = str(uuid4())
    with db_session(tenant_id=ctx.tenant_id) as conn:
        inc = conn.execute("SELECT * FROM security_incidents WHERE id = ? AND tenant_id = ?", (incident_id, ctx.tenant_id)).fetchone()
        if not inc:
            raise ApiError(404, "NOT_FOUND", "Incident not found")
        proj = conn.execute("SELECT id FROM projects WHERE tenant_id = ? LIMIT 1", (ctx.tenant_id,)).fetchone()
        if not proj:
            raise ApiError(400, "VALIDATION_ERROR", "Tenant requires at least one project for approval tracking")

        payload = {"incident_id": incident_id, "action_type": body.action_type, "target_ref": body.target_ref}
        risk_level = RISK_LEVEL_FOR_CLASS[risk_for(f"soc.{body.action_type}").cls]
        conn.execute(
            """
            INSERT INTO approval_requests
                (id, tenant_id, project_id, action_type, risk_level, payload, payload_hash, reason, status, expires_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
            """,
            (app_id, ctx.tenant_id, proj["id"], f"soc.{body.action_type}", risk_level, json.dumps(payload), hash_payload(payload), body.reason, utc_after(24), now),
        )
        conn.execute(
            """
            INSERT INTO incident_responses (id, tenant_id, incident_id, action_type, target_ref, status, approval_id, created_at, proposed_by)
            VALUES (?, ?, ?, ?, ?, 'pending_approval', ?, ?, ?)
            """,
            (resp_id, ctx.tenant_id, incident_id, body.action_type, body.target_ref, app_id, now, ctx.user_id),
        )
    metrics.inc("soc_responses_proposed_total")
    return ok_response(request, {"response_id": resp_id, "approval_id": app_id, "status": "pending_approval"}, status_code=201)


def _execute_soc_response(
    request: Request,
    response_id: str,
    ctx: TenantContext = Depends(require_perm("soc:respond")),
):
    response_id = require_uuid(response_id, "response_id")
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        resp_row = conn.execute("SELECT * FROM incident_responses WHERE id = ? AND tenant_id = ?", (response_id, ctx.tenant_id)).fetchone()
        if not resp_row:
            raise ApiError(404, "NOT_FOUND", "Incident response not found")
        if resp_row["status"] == "executed":
            raise ApiError(409, "CONFLICT", "Response already executed")

        app_row = conn.execute(
            "SELECT status FROM approval_requests WHERE id = ? AND tenant_id = ?",
            (resp_row["approval_id"], ctx.tenant_id),
        ).fetchone()
        if not app_row or app_row["status"] != "approved":
            metrics.inc("soc_responses_execute_denied_total")
            raise ApiError(403, "POLICY_DENIED", "Explicit human approval is required before executing incident response")

        result_payload = {"executed": True, "action_type": resp_row["action_type"], "target_ref": resp_row["target_ref"]}
        conn.execute(
            "UPDATE incident_responses SET status = 'executed', executed_by = ?, executed_at = ?, result_json = ? WHERE id = ? AND tenant_id = ?",
            (ctx.user_id, now, json.dumps(result_payload), response_id, ctx.tenant_id),
        )
        conn.execute(
            "UPDATE security_incidents SET status = 'contained', updated_at = ? WHERE id = ? AND tenant_id = ?",
            (now, resp_row["incident_id"], ctx.tenant_id),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action=f"soc.response_{resp_row['action_type']}",
            resource_type="incident_response",
            resource_id=response_id,
            outcome="success",
        )
    metrics.inc("soc_responses_executed_total")
    return ok_response(request, {"id": response_id, "status": "executed", "executed_at": now})

