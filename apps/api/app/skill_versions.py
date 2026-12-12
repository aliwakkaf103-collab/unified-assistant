"""Skill foundry ops 1+2: guided draft/validate/dry-run and version history (publish -> version N, rollback, diff).

Kept out of main.py on purpose. Nothing here executes a tool: dry-run is a plan, not a run.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import uuid4

from fastapi import Depends, FastAPI, Query, Request
from pydantic import BaseModel, Field

from app.db import db_session, utc_now
from app.deps import ApiError, TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import record_audit_event, require_uuid
from app.skill_signing import canonical_hash, sign_hash, verify_version
from providers.tool_gateway import ProductionToolGateway
from worker.skill_foundry import coded_errors, diff_manifests, draft_skill, dry_run_plan
from worker.skill_sandbox import _free_adapter_ready, validate_skill_manifest

_ROUTES: list[tuple[str, str, str, Any]] = []


def _route(method: str, path: str, summary: str):
    def deco(fn: Any) -> Any:
        _ROUTES.append((method, "/api/v1/skills" + path, summary, fn))
        return fn

    return deco


def register(app: FastAPI) -> None:
    """Register on the app itself (not an APIRouter) so app.routes and the OpenAPI contract stay in step."""
    for method, path, summary, fn in _ROUTES:
        getattr(app, method)(path, summary=summary, tags=["Skills"])(fn)


class SkillDraftBody(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=5000)
    wanted_tools: list[str] = Field(default_factory=list, max_length=20)


class SkillValidateBody(BaseModel):
    manifest: dict[str, Any] = Field(default_factory=dict)


class SkillDryRunBody(BaseModel):
    inputs: dict[str, Any] = Field(default_factory=dict)


class SkillRollbackBody(BaseModel):
    to_version: int | None = Field(default=None, ge=1)


def manifest_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    try:
        out = json.loads(value or "{}")
    except (TypeError, ValueError):
        return {}
    return out if isinstance(out, dict) else {}


def snapshot_skill(conn: Any, *, tenant_id: str, user_id: str, row: Any, note: str = "") -> int:
    """Append the skill's current content as the next version. Called inside the caller's transaction."""
    cur = conn.execute("SELECT COALESCE(MAX(version_no), 0) AS n FROM skill_versions WHERE skill_id = ? AND tenant_id = ?", (row["id"], tenant_id)).fetchone()
    n = int(cur["n"]) + 1
    manifest = manifest_dict(row["manifest"])
    digest = canonical_hash(json.loads(json.dumps(manifest, ensure_ascii=False)), row["description"] or "")
    signature, key_id = sign_hash(digest)
    conn.execute(
        "INSERT INTO skill_versions (id, tenant_id, skill_id, version_no, manifest, description, note, created_by, created_at, manifest_hash, signature, key_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (str(uuid4()), tenant_id, row["id"], n, json.dumps(manifest, ensure_ascii=False), row["description"] or "", note[:200], user_id, utc_now(), digest, signature, key_id),
    )
    return n


def _skill_row(conn: Any, skill_id: str, tenant_id: str) -> Any:
    row = conn.execute("SELECT * FROM skills WHERE id = ? AND tenant_id = ?", (skill_id, tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "NOT_FOUND", "Skill not found")
    return row


@_route("post", "/validate", "Validate a skill manifest without saving (coded errors)")
def validate_manifest(request: Request, body: SkillValidateBody, ctx: TenantContext = Depends(require_perm("skill:write"))):
    errs = validate_skill_manifest(body.manifest)
    return ok_response(request, {"valid": not errs, "errors": coded_errors(errs)})


@_route("post", "/draft", "Guided draft: build a safe draft manifest from a description (not saved)")
def guided_draft(request: Request, body: SkillDraftBody, ctx: TenantContext = Depends(require_perm("skill:write"))):
    d = draft_skill(body.name, body.description, wanted_tools=body.wanted_tools)
    d["validation_errors"] = coded_errors(d["validation_errors"])
    d["name"] = d["manifest"]["skill_id"]
    d["checksum"] = hashlib.sha256(json.dumps(d["manifest"], sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    d["available_tools"] = sorted(t["name"] for t in ProductionToolGateway().list_tools() if t.get("side_effect") is False)
    return ok_response(request, d)


@_route("post", "/{skill_id}/dry-run", "Dry-run: show what executing the skill would do, without running it")
def dry_run(request: Request, skill_id: str, body: SkillDryRunBody, ctx: TenantContext = Depends(require_perm("skill:write"))):
    skill_id = require_uuid(skill_id, "skill_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = _skill_row(conn, skill_id, ctx.tenant_id)
    if row["approval_status"] == "disabled":
        raise ApiError(409, "CONFLICT", "Cannot dry-run a disabled skill")
    plan = dry_run_plan(manifest_dict(row["manifest"]), body.inputs, ProductionToolGateway().list_tools(), adapter_ready=_free_adapter_ready())
    plan["approval_status"] = row["approval_status"]
    return ok_response(request, plan)


@_route("get", "/{skill_id}/history", "Published version history (newest first)")
def history(request: Request, skill_id: str, ctx: TenantContext = Depends(require_perm("skill:read"))):
    skill_id = require_uuid(skill_id, "skill_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        _skill_row(conn, skill_id, ctx.tenant_id)
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT version_no, note, created_by, created_at, manifest_hash, (signature IS NOT NULL) AS signed FROM skill_versions WHERE skill_id = ? AND tenant_id = ? ORDER BY version_no DESC LIMIT 100",
                (skill_id, ctx.tenant_id),
            ).fetchall()
        ]
    return ok_response(request, {"items": rows, "current": rows[0]["version_no"] if rows else None})


def _load_side(conn: Any, skill_id: str, tenant_id: str, ref: str, row: Any) -> tuple[dict[str, Any], str]:
    if ref == "draft":
        return manifest_dict(row["manifest"]), row["description"] or ""
    try:
        n = int(ref)
    except ValueError:
        raise ApiError(400, "VALIDATION_ERROR", "Version must be a number or 'draft'")
    v = conn.execute("SELECT manifest, description FROM skill_versions WHERE skill_id = ? AND tenant_id = ? AND version_no = ?", (skill_id, tenant_id, n)).fetchone()
    if not v:
        raise ApiError(404, "NOT_FOUND", f"Version {n} not found")
    return manifest_dict(v["manifest"]), v["description"] or ""


@_route("get", "/{skill_id}/diff", "Diff two versions (or a version against the working draft)")
def diff(
    request: Request,
    skill_id: str,
    from_: str = Query(alias="from", default=""),
    to: str = Query(default=""),
    ctx: TenantContext = Depends(require_perm("skill:read")),
):
    skill_id = require_uuid(skill_id, "skill_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = _skill_row(conn, skill_id, ctx.tenant_id)
        top = conn.execute("SELECT COALESCE(MAX(version_no), 0) AS n FROM skill_versions WHERE skill_id = ? AND tenant_id = ?", (skill_id, ctx.tenant_id)).fetchone()["n"]
        if top < 1 and not (from_ and to):
            raise ApiError(404, "NOT_FOUND", "No published versions yet")
        b_ref = to or str(top)
        a_ref = from_ or str(max(int(b_ref) - 1, 1) if b_ref.isdigit() else top)
        a, a_desc = _load_side(conn, skill_id, ctx.tenant_id, a_ref, row)
        b, b_desc = _load_side(conn, skill_id, ctx.tenant_id, b_ref, row)
    changes = diff_manifests(a, b)
    if a_desc != b_desc:
        changes.insert(0, {"path": "description", "change": "changed", "before": a_desc, "after": b_desc})
    return ok_response(request, {"from": a_ref, "to": b_ref, "changes": changes, "identical": not changes})


@_route("post", "/{skill_id}/rollback", "Roll back to a previous published version (default N-1)")
def rollback(request: Request, skill_id: str, body: SkillRollbackBody, ctx: TenantContext = Depends(require_perm("skill:approve"))):
    skill_id = require_uuid(skill_id, "skill_id")
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = _skill_row(conn, skill_id, ctx.tenant_id)
        if row["approval_status"] == "disabled":
            raise ApiError(409, "CONFLICT", "Cannot roll back a disabled skill")
        cur = int(conn.execute("SELECT COALESCE(MAX(version_no), 0) AS n FROM skill_versions WHERE skill_id = ? AND tenant_id = ?", (skill_id, ctx.tenant_id)).fetchone()["n"])
        target = body.to_version if body.to_version is not None else cur - 1
        if cur < 2 and body.to_version is None:
            raise ApiError(409, "CONFLICT", "No earlier version to roll back to")
        if target < 1 or target > cur:
            raise ApiError(404, "NOT_FOUND", f"Version {target} not found")
        v = conn.execute("SELECT manifest, description, manifest_hash, signature, key_id FROM skill_versions WHERE skill_id = ? AND tenant_id = ? AND version_no = ?", (skill_id, ctx.tenant_id, target)).fetchone()
        manifest = manifest_dict(v["manifest"])
        state = verify_version(canonical_hash(manifest, v["description"] or ""), v["manifest_hash"], v["signature"], v["key_id"])
        if state in {"hash_mismatch", "invalid"}:
            # The stored version no longer matches what was signed: never restore it.
            raise ApiError(409, "CONFLICT", f"Version {target} failed integrity check ({state})")
        errs = validate_skill_manifest(manifest)
        if errs:
            # Validation rules tighten over time: never re-publish content that would no longer pass.
            raise ApiError(409, "CONFLICT", "That version no longer passes validation: " + "; ".join(errs), {"errors": coded_errors(errs)})
        conn.execute(
            "UPDATE skills SET description = ?, manifest = ?, approval_status = 'published', approved_by = ?, approved_at = ?, changelog = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (v["description"], json.dumps(manifest, ensure_ascii=False), ctx.user_id, now, f"rollback to v{target}", now, skill_id, ctx.tenant_id),
        )
        new_row = _skill_row(conn, skill_id, ctx.tenant_id)
        new_no = snapshot_skill(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, row=new_row, note=f"rollback to v{target}")
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="skill.rolled_back",
            resource_type="skill",
            resource_id=skill_id,
            outcome="success",
            metadata={"from_version": cur, "to_version": target, "new_version": new_no},
        )
    return ok_response(request, {"id": skill_id, "approval_status": "published", "restored_version": target, "version_no": new_no})
