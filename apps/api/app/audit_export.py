"""S26: owner-only audit log export as CSV, capped.

Registered as its own module to keep main.py small (one import + one call).
The gate matches /admin/health: super_admin tier or the platform owner
allowlist, plus the explicit owner-email check so it stays owner-only after
lockdown is lifted. Rows come from the caller's active tenant only.
"""
from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import Depends, FastAPI, Query, Request
from fastapi.responses import PlainTextResponse

from app.db import db_session
from app.deps import ApiError, TenantContext
from app.lockdown import allowed_emails

EXPORT_MAX_ROWS = 5000
COLUMNS = ["occurred_at", "actor_type", "actor_id", "action", "resource_type", "resource_id", "outcome", "correlation_id", "metadata"]


def _require_owner(conn: Any, ctx: TenantContext) -> None:
    conn.set_user_context(ctx.user_id)
    me = conn.execute("SELECT email FROM users WHERE id = ?", (ctx.user_id,)).fetchone()
    if not me or str(me["email"]).strip().lower() not in allowed_emails():
        raise ApiError(403, "POLICY_DENIED", "Owner account only")


def build_csv(rows: list[Any]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(COLUMNS)
    for r in rows:
        writer.writerow(["" if r[c] is None else str(r[c]) for c in COLUMNS])
    return buf.getvalue()


def register_audit_export(app: FastAPI, *, require_tier: Any) -> None:
    @app.get("/api/v1/admin/audit-export", summary="Export the audit log as CSV (owner only, capped)", tags=["Admin"])
    def admin_audit_export(
        request: Request,
        limit: int = Query(default=1000, ge=1, le=EXPORT_MAX_ROWS),
        action: str | None = None,
        ctx: TenantContext = Depends(require_tier("super_admin")),
    ):
        with db_session(tenant_id=ctx.tenant_id) as conn:
            _require_owner(conn, ctx)
            query = "SELECT occurred_at, actor_type, actor_id, action, resource_type, resource_id, outcome, correlation_id, metadata FROM audit_events WHERE tenant_id = ?"
            params: list[Any] = [ctx.tenant_id]
            if action:
                query += " AND action = ?"
                params.append(action)
            query += " ORDER BY occurred_at DESC LIMIT ?"
            params.append(limit)
            rows = conn.execute(query, params).fetchall()
        return PlainTextResponse(
            build_csv(rows),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=audit-export.csv"},
        )
