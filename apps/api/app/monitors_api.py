"""M8 user-defined site monitors: GET/POST /api/v1/monitors, PATCH/DELETE /api/v1/monitors/{id}.

An owner/admin lists only the sites they explicitly authorize. Targets are checked with the same public-address
guard as web research (no private, loopback or metadata hosts, no credentials in the URL). At most
A30_MONITORS_MAX_PER_TENANT (default 10) monitors per tenant, interval at least 15 minutes.
"""
from __future__ import annotations

from app.envutil import env_int

import os
from typing import Literal
from uuid import uuid4

from fastapi import Depends, Request
from pydantic import BaseModel, Field

from app.db import db_session
from app.deps import ApiError, TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import record_audit_event, require_uuid, utc_now

MIN_INTERVAL = env_int("A30_MONITORS_MIN_INTERVAL_MINUTES", 15)


def max_per_tenant() -> int:
    try:
        return max(1, env_int("A30_MONITORS_MAX_PER_TENANT", 10))
    except ValueError:
        return 10


class MonitorCreate(BaseModel):
    kind: Literal["site"] = "site"
    target: str = Field(min_length=8, max_length=500)
    interval_minutes: int = Field(default=15, ge=15, le=1440)


class MonitorPatch(BaseModel):
    enabled: bool | None = None
    interval_minutes: int | None = Field(default=None, ge=15, le=1440)


def register_monitors(app) -> None:
    app.get("/api/v1/monitors", summary="List authorized site monitors", tags=["Monitoring"])(_list)
    app.post("/api/v1/monitors", status_code=201, summary="Authorize a site monitor", tags=["Monitoring"])(_create)
    app.patch("/api/v1/monitors/{monitor_id}", summary="Enable, disable or retime a monitor", tags=["Monitoring"])(_patch)
    app.delete("/api/v1/monitors/{monitor_id}", summary="Delete a monitor", tags=["Monitoring"])(_delete)


def _item(r) -> dict:
    return {
        "id": str(r["id"]), "kind": r["kind"], "target": r["target"], "interval_minutes": int(r["interval_minutes"]),
        "enabled": bool(r["enabled"]), "created_at": str(r["created_at"]),
        "last_run_at": None if r["last_run_at"] is None else str(r["last_run_at"]),
        "last_status": r["last_status"],
    }


def validate_target(target: str) -> str:
    from urllib.parse import urlsplit

    from app.services.safe_fetch import UnsafeUrlError, assert_public_url

    parts = urlsplit(target.strip())
    if parts.scheme not in ("http", "https") or parts.username or parts.password:
        raise ApiError(400, "VALIDATION_ERROR", "target must be an http(s) URL without credentials")
    try:
        normalized, _ips = assert_public_url(target.strip())
    except UnsafeUrlError as exc:
        raise ApiError(403, "FETCH_BLOCKED", f"target refused: {exc}") from None
    return normalized


def _list(request: Request, ctx: TenantContext = Depends(require_perm("notification:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = conn.execute("SELECT * FROM monitors WHERE tenant_id = ? ORDER BY created_at", (ctx.tenant_id,)).fetchall()
    return ok_response(request, {"items": [_item(r) for r in rows], "max": max_per_tenant()})


def _create(request: Request, body: MonitorCreate, ctx: TenantContext = Depends(require_perm("automation:control"))):
    target = validate_target(body.target)
    mid = str(uuid4())
    with db_session(tenant_id=ctx.tenant_id) as conn:
        n = int(conn.execute("SELECT count(*) AS n FROM monitors WHERE tenant_id = ?", (ctx.tenant_id,)).fetchone()["n"])
        if n >= max_per_tenant():
            raise ApiError(409, "QUOTA_EXCEEDED", f"at most {max_per_tenant()} monitors per tenant")
        conn.execute(
            "INSERT INTO monitors (id, tenant_id, kind, target, interval_minutes, enabled, created_by, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (mid, ctx.tenant_id, body.kind, target, body.interval_minutes, True, ctx.user_id, utc_now()),
        )
        record_audit_event(conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="monitor.created", resource_type="monitor", resource_id=mid, outcome="success", correlation_id=ctx.correlation_id, metadata={"kind": body.kind, "interval_minutes": body.interval_minutes})
        row = conn.execute("SELECT * FROM monitors WHERE id = ? AND tenant_id = ?", (mid, ctx.tenant_id)).fetchone()
    return ok_response(request, _item(row), status_code=201)


def _patch(request: Request, monitor_id: str, body: MonitorPatch, ctx: TenantContext = Depends(require_perm("automation:control"))):
    require_uuid(monitor_id, "monitor_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT * FROM monitors WHERE id = ? AND tenant_id = ?", (monitor_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "monitor not found")
        enabled = row["enabled"] if body.enabled is None else body.enabled
        interval = row["interval_minutes"] if body.interval_minutes is None else body.interval_minutes
        conn.execute("UPDATE monitors SET enabled = ?, interval_minutes = ? WHERE id = ? AND tenant_id = ?", (enabled, interval, monitor_id, ctx.tenant_id))
        record_audit_event(conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="monitor.updated", resource_type="monitor", resource_id=monitor_id, outcome="success", correlation_id=ctx.correlation_id, metadata={})
        row = conn.execute("SELECT * FROM monitors WHERE id = ? AND tenant_id = ?", (monitor_id, ctx.tenant_id)).fetchone()
    return ok_response(request, _item(row))


def _delete(request: Request, monitor_id: str, ctx: TenantContext = Depends(require_perm("automation:control"))):
    require_uuid(monitor_id, "monitor_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        cur = conn.execute("DELETE FROM monitors WHERE id = ? AND tenant_id = ?", (monitor_id, ctx.tenant_id))
        if getattr(cur, "rowcount", 1) == 0:
            raise ApiError(404, "NOT_FOUND", "monitor not found")
        record_audit_event(conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="monitor.deleted", resource_type="monitor", resource_id=monitor_id, outcome="success", correlation_id=ctx.correlation_id, metadata={})
    return ok_response(request, {"id": monitor_id, "deleted": True})
