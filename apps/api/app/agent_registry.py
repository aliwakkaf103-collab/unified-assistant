"""M7 slice 1: evaluations, structured agent messages and a supervisor scan. Kept out of main.py on purpose.

- Evaluations are evidence per definition version. A definition whose policies set require_evaluation=true
  cannot be approved until its latest evaluation passed (check_evaluation_gate, called from approve).
  Definitions without that flag approve exactly as before.
- Agent messages are structured (kind, task_id, correlation_id, payload, optional confidence). Writing one
  needs agent:write and the task must belong to the caller's tenant.
- The supervisor scan reads tasks and messages and records at most one OPEN finding per (task, kind):
  timeout (running past deadline_at), repeated_failure (failed with attempts used up), low_confidence
  (a result message under the threshold). It only records; it never changes a task. Resolving is explicit.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import Depends, FastAPI, Query, Request
from pydantic import BaseModel, Field

from app.db import db_session, utc_now
from app.deps import ApiError, TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import json_param, parse_json_field, record_audit_event, require_uuid

LOW_CONFIDENCE = 0.5
MESSAGE_KINDS = ("request", "result", "handoff", "escalation", "info")
FINDING_KINDS = ("timeout", "repeated_failure", "low_confidence")


class EvaluationBody(BaseModel):
    suite: str = Field(min_length=1, max_length=100)
    score: float = Field(ge=0.0, le=1.0)
    passed: bool
    evidence: dict[str, Any] = Field(default_factory=dict)


class MessageBody(BaseModel):
    task_id: str
    correlation_id: str = Field(min_length=1, max_length=200)
    kind: str
    payload: dict[str, Any] = Field(default_factory=dict)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    sender_instance_id: str | None = None
    recipient_instance_id: str | None = None


def check_evaluation_gate(conn: Any, defn: Any) -> None:
    """Raise 409 when the definition requires an evaluation and its latest one is missing or failed."""
    policies = parse_json_field(defn["policies"], {})
    if not (isinstance(policies, dict) and policies.get("require_evaluation") is True):
        return
    row = conn.execute(
        "SELECT passed FROM agent_evaluations WHERE tenant_id = ? AND definition_id = ? ORDER BY created_at DESC LIMIT 1",
        (str(defn["tenant_id"]), str(defn["id"])),
    ).fetchone()
    if not row or not bool(row["passed"]):
        raise ApiError(409, "CONFLICT", "This agent definition requires a passing evaluation before approval")


def _as_dt(v: Any) -> datetime | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _open_finding(conn: Any, tenant_id: str, task_id: str, kind: str, detail: str, now: str) -> bool:
    exists = conn.execute(
        "SELECT 1 FROM supervisor_findings WHERE tenant_id = ? AND task_id = ? AND kind = ? AND resolved_at IS NULL",
        (tenant_id, task_id, kind),
    ).fetchone()
    if exists:
        return False
    conn.execute(
        "INSERT INTO supervisor_findings (id, tenant_id, task_id, kind, detail, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (str(uuid4()), tenant_id, task_id, kind, detail[:500], now),
    )
    return True


def supervisor_scan(conn: Any, tenant_id: str, now_utc: datetime | None = None) -> list[dict[str, str]]:
    """Record new findings for this tenant. Returns only the findings opened by this call."""
    now_dt = now_utc or datetime.now(timezone.utc)
    now = utc_now()
    opened: list[dict[str, str]] = []

    def add(task_id: str, kind: str, detail: str) -> None:
        if _open_finding(conn, tenant_id, task_id, kind, detail, now):
            opened.append({"task_id": task_id, "kind": kind, "detail": detail})

    for r in conn.execute(
        "SELECT id, deadline_at FROM tasks WHERE tenant_id = ? AND status IN ('running', 'retrying') AND deadline_at IS NOT NULL",
        (tenant_id,),
    ).fetchall():
        d = _as_dt(r["deadline_at"])
        if d is not None and d < now_dt:
            add(str(r["id"]), "timeout", f"deadline passed at {d.isoformat()}")
    for r in conn.execute(
        "SELECT id, attempt_count, max_attempts FROM tasks WHERE tenant_id = ? AND status = 'failed'",
        (tenant_id,),
    ).fetchall():
        if int(r["attempt_count"]) >= int(r["max_attempts"]):
            add(str(r["id"]), "repeated_failure", f"failed after {int(r['attempt_count'])} attempts")
    for r in conn.execute(
        "SELECT task_id, confidence FROM agent_messages WHERE tenant_id = ? AND kind = 'result' AND confidence IS NOT NULL AND confidence < ?",
        (tenant_id, LOW_CONFIDENCE),
    ).fetchall():
        add(str(r["task_id"]), "low_confidence", f"result confidence {float(r['confidence']):.2f} below {LOW_CONFIDENCE}")
    return opened


def _load_definition(conn: Any, tenant_id: str, definition_id: str):
    row = conn.execute("SELECT * FROM agent_definitions WHERE id = ? AND tenant_id = ?", (definition_id, tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "NOT_FOUND", "Agent definition not found")
    return row


def _eval_out(r: Any) -> dict[str, Any]:
    return {
        "id": str(r["id"]), "definition_id": str(r["definition_id"]), "definition_version": int(r["definition_version"]),
        "suite": r["suite"], "score": float(r["score"]), "passed": bool(r["passed"]),
        "evidence": parse_json_field(r["evidence"], {}), "created_at": str(r["created_at"]),
    }


def record_evaluation(request: Request, definition_id: str, body: EvaluationBody, ctx: TenantContext = Depends(require_perm("agent:write"))):
    definition_id = require_uuid(definition_id, "definition_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        d = _load_definition(conn, ctx.tenant_id, definition_id)
        eid, now = str(uuid4()), utc_now()
        conn.execute(
            "INSERT INTO agent_evaluations (id, tenant_id, definition_id, definition_version, suite, score, passed, evidence, created_by, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (eid, ctx.tenant_id, definition_id, int(d["version"]), body.suite, body.score, bool(body.passed), json_param(body.evidence), ctx.user_id, now),
        )
        record_audit_event(
            conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="agent_evaluation.recorded",
            resource_type="agent_definition", resource_id=definition_id, outcome="success",
            correlation_id=ctx.correlation_id, trace_id=ctx.trace_id, metadata={"suite": body.suite, "passed": bool(body.passed)},
        )
    return ok_response(request, {"id": eid, "definition_id": definition_id, "definition_version": int(d["version"]), "passed": bool(body.passed), "created_at": now}, status_code=201)


def list_evaluations(request: Request, definition_id: str, ctx: TenantContext = Depends(require_perm("agent:read"))):
    definition_id = require_uuid(definition_id, "definition_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        _load_definition(conn, ctx.tenant_id, definition_id)
        rows = conn.execute(
            "SELECT * FROM agent_evaluations WHERE tenant_id = ? AND definition_id = ? ORDER BY created_at DESC LIMIT 100",
            (ctx.tenant_id, definition_id),
        ).fetchall()
    return ok_response(request, {"items": [_eval_out(r) for r in rows]})


def post_message(request: Request, body: MessageBody, ctx: TenantContext = Depends(require_perm("agent:write"))):
    task_id = require_uuid(body.task_id, "task_id")
    if body.kind not in MESSAGE_KINDS:
        raise ApiError(400, "VALIDATION_ERROR", f"kind must be one of {', '.join(MESSAGE_KINDS)}")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        if not conn.execute("SELECT 1 FROM tasks WHERE id = ? AND tenant_id = ?", (task_id, ctx.tenant_id)).fetchone():
            raise ApiError(404, "NOT_FOUND", "Task not found")
        mid, now = str(uuid4()), utc_now()
        conn.execute(
            "INSERT INTO agent_messages (id, tenant_id, task_id, correlation_id, sender_instance_id, recipient_instance_id, kind, payload, confidence, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (mid, ctx.tenant_id, task_id, body.correlation_id, body.sender_instance_id, body.recipient_instance_id, body.kind, json_param(body.payload), body.confidence, now),
        )
    return ok_response(request, {"id": mid, "task_id": task_id, "kind": body.kind, "created_at": now}, status_code=201)


def list_messages(request: Request, task_id: str = Query(...), ctx: TenantContext = Depends(require_perm("agent:read"))):
    task_id = require_uuid(task_id, "task_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = conn.execute(
            "SELECT * FROM agent_messages WHERE tenant_id = ? AND task_id = ? ORDER BY created_at ASC LIMIT 200",
            (ctx.tenant_id, task_id),
        ).fetchall()
    items = [
        {"id": str(r["id"]), "task_id": str(r["task_id"]), "correlation_id": r["correlation_id"], "kind": r["kind"],
         "payload": parse_json_field(r["payload"], {}), "confidence": r["confidence"], "created_at": str(r["created_at"])}
        for r in rows
    ]
    return ok_response(request, {"items": items})


def run_scan(request: Request, ctx: TenantContext = Depends(require_perm("agent:write"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        opened = supervisor_scan(conn, ctx.tenant_id)
    return ok_response(request, {"opened": opened, "count": len(opened)})


def list_findings(request: Request, open_only: bool = True, ctx: TenantContext = Depends(require_perm("agent:read"))):
    q = "SELECT * FROM supervisor_findings WHERE tenant_id = ?"
    if open_only:
        q += " AND resolved_at IS NULL"
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = conn.execute(q + " ORDER BY created_at DESC LIMIT 200", (ctx.tenant_id,)).fetchall()
    return ok_response(request, {"items": [
        {"id": str(r["id"]), "task_id": str(r["task_id"]), "kind": r["kind"], "detail": r["detail"],
         "created_at": str(r["created_at"]), "resolved_at": None if r["resolved_at"] is None else str(r["resolved_at"])} for r in rows]})


def resolve_finding(request: Request, finding_id: str, ctx: TenantContext = Depends(require_perm("agent:write"))):
    finding_id = require_uuid(finding_id, "finding_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT id, resolved_at FROM supervisor_findings WHERE id = ? AND tenant_id = ?", (finding_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Finding not found")
        now = utc_now()
        if row["resolved_at"] is None:
            conn.execute("UPDATE supervisor_findings SET resolved_at = ? WHERE id = ? AND tenant_id = ?", (now, finding_id, ctx.tenant_id))
    return ok_response(request, {"id": finding_id, "resolved": True})


def get_resolved(request: Request, definition_id: str, ctx: TenantContext = Depends(require_perm("agent:read"))):
    from worker.agents import resolve_effective_policy

    definition_id = require_uuid(definition_id, "definition_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = _load_definition(conn, ctx.tenant_id, definition_id)
    eff = resolve_effective_policy(parse_json_field(row["capabilities"], []), parse_json_field(row["policies"], {}))
    clamped = eff.pop("clamped")
    return ok_response(request, {"definition_id": definition_id, "version": int(row["version"]), "status": row["status"], "effective": eff, "clamped": clamped})


def register_agent_registry(app: FastAPI) -> None:
    t = ["Agents"]
    app.post("/api/v1/agents/definitions/{definition_id}/evaluations", status_code=201, summary="Record an evaluation for an agent definition", tags=t)(record_evaluation)
    app.get("/api/v1/agents/definitions/{definition_id}/evaluations", summary="List evaluations for an agent definition", tags=t)(list_evaluations)
    app.get("/api/v1/agents/definitions/{definition_id}/resolved", summary="Effective limits of an agent definition after platform ceilings", tags=t)(get_resolved)
    app.post("/api/v1/agents/messages", status_code=201, summary="Post a structured agent message", tags=t)(post_message)
    app.get("/api/v1/agents/messages", summary="List agent messages for a task", tags=t)(list_messages)
    app.post("/api/v1/agents/supervisor/scan", summary="Run the supervisor scan", tags=t)(run_scan)
    app.get("/api/v1/agents/supervisor/findings", summary="List supervisor findings", tags=t)(list_findings)
    app.post("/api/v1/agents/supervisor/findings/{finding_id}/resolve", summary="Resolve a supervisor finding", tags=t)(resolve_finding)
