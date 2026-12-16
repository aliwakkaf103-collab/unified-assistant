"""Device routes: GET /api/v1/devices and POST /api/v1/devices/enroll.

Extracted from main.py 2026-12-06 (route-group split, audit item 8). Handlers
unchanged; deps come from the shared modules, not from main.
"""

from __future__ import annotations

import json
from uuid import uuid4

from fastapi import Depends, Query, Request

from app.db import db_session
from app.deps import TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import record_audit_event, utc_now
from contracts import DeviceEnrollRequest


def register_devices(app) -> None:
    app.get("/api/v1/devices", summary="List enrolled devices", tags=["Devices"])(_list_devices)
    app.post("/api/v1/devices/enroll", status_code=201, summary="Enroll device", tags=["Devices"])(_enroll_device)


def _list_devices(request: Request, limit: int = Query(default=100, ge=1, le=200), ctx: TenantContext = Depends(require_perm("device:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM devices WHERE tenant_id = ? ORDER BY created_at DESC LIMIT ?", (ctx.tenant_id, limit)).fetchall()]
    for row in rows:
        # SQLite stores capabilities as JSON text and shizuku_available as 0/1; PostgreSQL returns native types.
        caps = row.get("capabilities")
        if isinstance(caps, str):
            try:
                row["capabilities"] = json.loads(caps)
            except ValueError:
                row["capabilities"] = {}
        row["shizuku_available"] = bool(row.get("shizuku_available"))
    return ok_response(request, {"items": rows, "next_cursor": None})


def _enroll_device(request: Request, body: DeviceEnrollRequest, ctx: TenantContext = Depends(require_perm("device:write"))):
    device_id = str(uuid4())
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        shizuku_val = body.shizuku_available if conn.dialect == "postgresql" else int(body.shizuku_available)
        conn.execute(
            """
            INSERT INTO devices (id, tenant_id, user_id, platform, device_name, model, os_version, capabilities, shizuku_available, status, last_seen_at, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?)
            """,
            (device_id, ctx.tenant_id, ctx.user_id, body.platform, body.device_name, body.model, body.os_version, json.dumps(body.capabilities), shizuku_val, now, now, now),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="device.enrolled",
            resource_type="device",
            resource_id=device_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": device_id, "platform": body.platform, "device_name": body.device_name, "status": "active"}, status_code=201)
