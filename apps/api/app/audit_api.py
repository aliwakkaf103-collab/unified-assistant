"""Audit group: restricted-role audit event listing.

Extracted from main.py (main.py split, slice 20). Handlers are private; register_audit()
attaches them to the app.
"""
from __future__ import annotations

from typing import Any

from fastapi import Depends, Query, Request

from app.db import db_session
from app.deps import require_perm
from app.envelope import ok_response
from app.helpers import _decode_ts_cursor, _encode_ts_cursor
from domain import TenantContext


def register_audit(app) -> None:
    app.get("/api/v1/audit/events", summary="List audit events", tags=["Audit"])(_list_audit_events)
    app.get("/api/v1/audit/verify", summary="Verify the audit hash chain", tags=["Audit"])(_verify_audit_chain)


def _list_audit_events(
    request: Request,
    action: str | None = None,
    resource_type: str | None = None,
    sort_order: str = Query(default="desc", pattern=r"^(asc|desc)$"),
    cursor: str | None = None,
    limit: int = Query(default=25, ge=1, le=100),
    ctx: TenantContext = Depends(require_perm("audit:read")),
):
    op = "<" if sort_order == "desc" else ">"
    order = "DESC" if sort_order == "desc" else "ASC"
    with db_session(tenant_id=ctx.tenant_id) as conn:
        sql = "SELECT * FROM audit_events WHERE tenant_id = ?"
        params: list[Any] = [ctx.tenant_id]
        if action:
            sql += " AND action = ?"
            params.append(action)
        if resource_type:
            sql += " AND resource_type = ?"
            params.append(resource_type)
        if cursor:
            # Composite "<occurred_at>|<id>" cursor: events sharing a timestamp are not skipped.
            # A bare timestamp (older clients) still works.
            c_ts, _, c_id = _decode_ts_cursor(cursor).partition("|")
            if c_id:
                sql += f" AND (occurred_at {op} ? OR (occurred_at = ? AND id {op} ?))"
                params.extend([c_ts, c_ts, c_id])
            else:
                sql += f" AND occurred_at {op} ?"
                params.append(c_ts)
        sql += f" ORDER BY occurred_at {order}, id {order} LIMIT ?"
        params.append(limit + 1)
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    next_cursor = _encode_ts_cursor(rows[limit - 1]["occurred_at"], rows[limit - 1]["id"]) if len(rows) > limit else None
    return ok_response(request, {"items": rows[:limit], "next_cursor": next_cursor})


def _verify_audit_chain(request: Request, ctx: TenantContext = Depends(require_perm("audit:read"))):
    from app.audit_chain import verify_chain

    with db_session(tenant_id=ctx.tenant_id) as conn:
        result = verify_chain(conn, ctx.tenant_id)
    return ok_response(request, result)
