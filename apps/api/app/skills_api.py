"""Skills group: skill CRUD, lifecycle (test/publish/execute) and run history.

Extracted from main.py (main.py split, slice 15). Handlers are private; register_skills()
attaches them to the app. Dependencies come from app.* and worker.* modules, never from
main (circular import).
"""
from __future__ import annotations

import json
import os
from uuid import uuid4

from fastapi import Depends, Query, Request

from app.skill_scan import scan_manifest_for_secrets
from app.db import db_session
from app.deps import ApiError, require_perm
from app.envelope import ok_response
from app.helpers import json_param, record_audit_event, require_uuid, utc_now
from app.skill_foundry_api import is_builtin_manifest, skill_quota_guard
from app.skill_signing import canonical_hash, verify_version
from app.skill_versions import snapshot_skill
from contracts import SkillCreateRequest, SkillExecuteRequest, SkillUpdateRequest
from domain import TenantContext
from worker.skill_foundry import coded_errors
from worker.skill_sandbox import SkillSandboxRunner, SkillSandboxUnavailableError, SkillSandboxViolation, validate_skill_manifest


def register_skills(app) -> None:
    app.get("/api/v1/skills", summary="List skills", tags=["Skills"])(_list_skills)
    app.post("/api/v1/skills", status_code=201, summary="Propose skill", tags=["Skills"])(_create_skill)
    app.post("/api/v1/skills/{skill_id}/activate", summary="Approve and activate skill", tags=["Skills"])(_activate_skill)
    app.get("/api/v1/skills/{skill_id}", summary="Get skill details and manifest", tags=["Skills"])(_get_skill)
    app.patch("/api/v1/skills/{skill_id}", summary="Update skill manifest or disable skill", tags=["Skills"])(_update_skill)
    app.delete("/api/v1/skills/{skill_id}", summary="Disable/delete skill", tags=["Skills"])(_delete_skill)
    app.get("/api/v1/skills/{skill_id}/versions", summary="List versions for skill name", tags=["Skills"])(_list_skill_versions)
    app.post("/api/v1/skills/{skill_id}/test", summary="Run static security check and sandbox test on skill", tags=["Skills"])(_test_skill)
    app.post("/api/v1/skills/{skill_id}/publish", summary="Publish tested/approved skill", tags=["Skills"])(_publish_skill)
    app.post("/api/v1/skills/{skill_id}/execute", summary="Execute published skill inside isolated sandbox", tags=["Skills"])(_execute_skill)
    app.get("/api/v1/skills/{skill_id}/runs", summary="List skill execution history", tags=["Skills"])(_list_skill_runs)


def _list_skills(request: Request, limit: int = Query(default=100, ge=1, le=200), ctx: TenantContext = Depends(require_perm("skill:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM skills WHERE tenant_id = ? AND category <> 'template' ORDER BY created_at DESC LIMIT ?", (ctx.tenant_id, limit)).fetchall()]
    return ok_response(request, {"items": rows, "next_cursor": None})


def _create_skill(request: Request, body: SkillCreateRequest, ctx: TenantContext = Depends(require_perm("skill:write"))):
    # PATCH validates manifests, but create accepted any dict: a malformed or
    # over-privileged manifest (forbidden permissions, unregistered tools,
    # host-fs access) entered the pipeline and was only caught at test time,
    # leaving a bad draft that looks ready to test. Validate non-empty
    # manifests up front; an empty manifest is a valid stub draft.
    if body.manifest:
        errs = validate_skill_manifest(body.manifest)
        if errs:
            raise ApiError(400, "VALIDATION_ERROR", "; ".join(errs), {"errors": coded_errors(errs)})
    skill_id = str(uuid4())
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        if conn.execute("SELECT 1 FROM skills WHERE tenant_id = ? AND name = ? AND version = ?", (ctx.tenant_id, body.name, body.version)).fetchone():
            raise ApiError(409, "CONFLICT", "Skill name and version already exist")
        conn.execute(
            """
            INSERT INTO skills (id, tenant_id, name, version, description, manifest, checksum, risk_level, approval_status, created_by, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'draft', ?, ?, ?)
            """,
            (skill_id, ctx.tenant_id, body.name, body.version, body.description, json.dumps(body.manifest), body.checksum, body.risk_level, ctx.user_id, now, now),
        )
    return ok_response(request, {"id": skill_id, "name": body.name, "version": body.version, "approval_status": "draft"}, status_code=201)


def _activate_skill(request: Request, skill_id: str, ctx: TenantContext = Depends(require_perm("skill:approve"))):
    skill_id = require_uuid(skill_id, "skill_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT * FROM skills WHERE id = ? AND tenant_id = ?", (skill_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Skill not found")
        if row["approval_status"] not in ("draft", "tested", "approved"):
            raise ApiError(409, "CONFLICT", f"Cannot activate a skill that is {row['approval_status']}")
        now = utc_now()
        conn.execute(
            "UPDATE skills SET approval_status = 'approved', approved_by = ?, approved_at = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (ctx.user_id, now, now, skill_id, ctx.tenant_id),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="skill.activated",
            resource_type="skill",
            resource_id=skill_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": skill_id, "approval_status": "approved", "approved_at": now})



def _get_skill(request: Request, skill_id: str, ctx: TenantContext = Depends(require_perm("skill:read"))):
    skill_id = require_uuid(skill_id, "skill_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT * FROM skills WHERE id = ? AND tenant_id = ?", (skill_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "NOT_FOUND", "Skill not found")
    return ok_response(request, dict(row))


def _update_skill(
    request: Request,
    skill_id: str,
    body: SkillUpdateRequest,
    ctx: TenantContext = Depends(require_perm("skill:write")),
):
    skill_id = require_uuid(skill_id, "skill_id")
    if body.manifest is not None:
        errs = validate_skill_manifest(body.manifest)
        if errs:
            raise ApiError(400, "VALIDATION_ERROR", "; ".join(errs), {"errors": coded_errors(errs)})

    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT * FROM skills WHERE id = ? AND tenant_id = ?", (skill_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Skill not found")
        desc = body.description if body.description is not None else row["description"]
        manifest_val = json.dumps(body.manifest, ensure_ascii=False) if body.manifest is not None else json_param(row["manifest"])
        status = body.approval_status if body.approval_status is not None else row["approval_status"]
        if body.manifest is not None and status in ("tested", "approved", "published"):
            # An edited manifest was never tested or approved: send it back through review.
            status = "draft"
        conn.execute(
            "UPDATE skills SET description = ?, manifest = ?, changelog = ?, approval_status = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (desc, manifest_val, body.changelog, status, now, skill_id, ctx.tenant_id),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="skill.updated",
            resource_type="skill",
            resource_id=skill_id,
            outcome="success",
        )
    return ok_response(request, {"id": skill_id, "approval_status": status, "updated_at": now})


def _delete_skill(request: Request, skill_id: str, ctx: TenantContext = Depends(require_perm("skill:write"))):
    skill_id = require_uuid(skill_id, "skill_id")
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT id FROM skills WHERE id = ? AND tenant_id = ?", (skill_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Skill not found")
        conn.execute("UPDATE skills SET approval_status = 'disabled', updated_at = ? WHERE id = ? AND tenant_id = ?", (now, skill_id, ctx.tenant_id))
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="skill.disabled",
            resource_type="skill",
            resource_id=skill_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": skill_id, "approval_status": "disabled"})


def _list_skill_versions(request: Request, skill_id: str, ctx: TenantContext = Depends(require_perm("skill:read"))):
    skill_id = require_uuid(skill_id, "skill_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT name FROM skills WHERE id = ? AND tenant_id = ?", (skill_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Skill not found")
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT id, name, version, approval_status, created_at, updated_at FROM skills WHERE tenant_id = ? AND name = ? ORDER BY created_at DESC",
                (ctx.tenant_id, row["name"]),
            ).fetchall()
        ]
    return ok_response(request, {"items": rows})


def _test_skill(request: Request, skill_id: str, ctx: TenantContext = Depends(require_perm("skill:write"))):
    skill_id = require_uuid(skill_id, "skill_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT * FROM skills WHERE id = ? AND tenant_id = ?", (skill_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Skill not found")
        if row["approval_status"] == "disabled":
            # Testing would rewrite the status to tested/rejected and silently re-enable a disabled skill.
            raise ApiError(409, "CONFLICT", "Cannot test a disabled skill")
        manifest = row["manifest"] if isinstance(row["manifest"], dict) else json.loads(row["manifest"] or "{}")
        runner = SkillSandboxRunner()
        report = runner.run_static_security_checks(manifest)
        scan = scan_manifest_for_secrets(manifest, row["description"] or "")
        # M6 evidence: bind the report to the exact content tested; manifest-only skills have no code to scan.
        report["evidence"] = {
            "manifest_hash": canonical_hash(manifest, row["description"] or ""),
            "scanners": {"applicable": True, "secret_patterns": scan, "code_artifact": "none (manifest-only skill)"},
        }
        if not scan["passed"]:
            report["passed"] = False
            report.setdefault("errors", []).append("Skill contains a credential-looking string; remove it before testing")
        new_status = "tested" if report["passed"] else "rejected"
        conn.execute(
            "UPDATE skills SET approval_status = ?, last_test_report = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (new_status, json.dumps(report, ensure_ascii=False), utc_now(), skill_id, ctx.tenant_id),
        )
    if not report["passed"]:
        raise ApiError(400, "VALIDATION_ERROR", "; ".join(report["errors"]), {"errors": coded_errors(report["errors"])})
    return ok_response(request, {"id": skill_id, "approval_status": new_status, "report": report})


def _publish_skill(request: Request, skill_id: str, ctx: TenantContext = Depends(require_perm("skill:approve"))):
    skill_id = require_uuid(skill_id, "skill_id")
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT * FROM skills WHERE id = ? AND tenant_id = ?", (skill_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Skill not found")
        if row["approval_status"] not in {"tested", "approved"}:
            raise ApiError(409, "CONFLICT", "Skill must pass sandbox testing before publishing")
        try:
            rep = json.loads(row["last_test_report"]) if isinstance(row["last_test_report"], str) else (row["last_test_report"] or {})
        except (TypeError, ValueError):
            rep = {}
        if os.environ.get("A30_REQUIRE_SEPARATE_APPROVER", "").lower() in {"1", "true", "yes"} and row["created_by"] == ctx.user_id:
            raise ApiError(403, "POLICY_DENIED", "Separation of duties: a skill cannot be published by its creator")
        tested_hash = (rep.get("evidence") or {}).get("manifest_hash") if isinstance(rep, dict) else None
        if tested_hash:
            pm = row["manifest"] if isinstance(row["manifest"], dict) else json.loads(row["manifest"] or "{}")
            if tested_hash != canonical_hash(pm, row["description"] or ""):
                raise ApiError(409, "CONFLICT", "Test evidence is stale: the skill changed after it was tested. Test it again")
        version_no = snapshot_skill(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, row=row, note="publish")
        conn.execute(
            "UPDATE skills SET approval_status = 'published', approved_by = ?, approved_at = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (ctx.user_id, now, now, skill_id, ctx.tenant_id),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="skill.published",
            resource_type="skill",
            resource_id=skill_id,
            outcome="success",
            metadata={"version_no": version_no},
        )
    return ok_response(request, {"id": skill_id, "approval_status": "published", "approved_at": now, "version_no": version_no})


def _execute_skill(
    request: Request,
    skill_id: str,
    body: SkillExecuteRequest,
    ctx: TenantContext = Depends(require_perm("skill:read")),
):
    skill_id = require_uuid(skill_id, "skill_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT * FROM skills WHERE id = ? AND tenant_id = ?", (skill_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Skill not found")
        if row["approval_status"] not in {"published", "approved"}:
            raise ApiError(403, "POLICY_DENIED", "Only published/approved skills can be executed")
        manifest = row["manifest"] if isinstance(row["manifest"], dict) else json.loads(row["manifest"] or "{}")
        if is_builtin_manifest(manifest):
            raise ApiError(409, "CONFLICT", "Built-in templates run from the template gallery")
        latest = conn.execute(
            "SELECT manifest_hash, signature, key_id FROM skill_versions WHERE skill_id = ? AND tenant_id = ? ORDER BY version_no DESC LIMIT 1",
            (skill_id, ctx.tenant_id),
        ).fetchone()
        if latest and row["approval_status"] == "published" and latest["signature"]:
            state = verify_version(canonical_hash(manifest, row["description"] or ""), latest["manifest_hash"], latest["signature"], latest["key_id"])
            if state in {"hash_mismatch", "invalid"}:
                raise ApiError(409, "CONFLICT", f"Published skill failed signature check ({state})")
        skill_quota_guard(conn, ctx.tenant_id)

    runner = SkillSandboxRunner()
    try:
        # approval_valid deliberately not taken from the request body: a client
        # asserting its own approval bypasses the side-effect tool gate. Direct
        # skill execution has no approval linkage yet, so it always runs
        # unapproved (side-effect tools return requires_approval).
        res = runner.execute_skill(
            tenant_id=ctx.tenant_id,
            manifest=manifest,
            inputs=body.inputs,
        )
    except SkillSandboxUnavailableError as exc:
        raise ApiError(503, "SERVICE_UNAVAILABLE", str(exc))
    except SkillSandboxViolation as exc:
        raise ApiError(403, "POLICY_DENIED", str(exc))

    run_id = str(uuid4())
    now = utc_now()
    run_status = "completed" if res.ok else "failed"
    with db_session(tenant_id=ctx.tenant_id) as conn:
        conn.execute(
            """
            INSERT INTO skill_runs (id, tenant_id, skill_id, version, triggered_by, status, input_json, output_json, error_detail, duration_ms, sandbox_runtime, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                ctx.tenant_id,
                skill_id,
                row["version"],
                ctx.user_id,
                run_status,
                json.dumps(body.inputs, ensure_ascii=False),
                json.dumps(res.output, ensure_ascii=False),
                res.error,
                res.duration_ms,
                res.sandbox_runtime,
                now,
            ),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="skill.executed",
            resource_type="skill_run",
            resource_id=run_id,
            outcome="success" if res.ok else "failed",
        )
    return ok_response(request, {"run_id": run_id, "status": run_status, "output": res.output, "error": res.error, "duration_ms": res.duration_ms})


def _list_skill_runs(request: Request, skill_id: str, ctx: TenantContext = Depends(require_perm("skill:read"))):
    skill_id = require_uuid(skill_id, "skill_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM skill_runs WHERE tenant_id = ? AND skill_id = ? ORDER BY created_at DESC LIMIT 50",
                (ctx.tenant_id, skill_id),
            ).fetchall()
        ]
    return ok_response(request, {"items": rows})
