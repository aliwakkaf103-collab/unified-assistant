"""Notification routes: list, read-all, mark-read under /api/v1/notifications.

Extracted from main.py 2026-12-06 (route-group split, audit item 8). Handlers
unchanged; deps come from the shared modules, not from main.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from fastapi import Depends, Query, Request

from app.db import db_session
from app.deps import ApiError, TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import _decode_ts_cursor, _encode_ts_cursor, iso_utc, require_uuid, utc_now
from app.quiet_hours import annotate_silenced


def register_notifications(app) -> None:
    app.get("/api/v1/notifications", summary="List notifications", tags=["Notifications"])(_list_notifications)
    app.post("/api/v1/notifications/read-all", summary="Mark all of the caller's notifications read", tags=["Notifications"])(
        _mark_all_notifications_read
    )
    app.post("/api/v1/notifications/{notification_id}/read", summary="Mark notification read", tags=["Notifications"])(
        _mark_notification_read
    )


def _list_notifications(
    request: Request,
    cursor: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    unread_only: bool = False,
    ctx: TenantContext = Depends(require_perm("notification:read")),
):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        sql = "SELECT * FROM notifications WHERE tenant_id = ? AND user_id = ?"
        params: list[Any] = [ctx.tenant_id, ctx.user_id]
        if unread_only:
            sql += " AND read_at IS NULL"
        if cursor:
            # Same composite "<created_at>|<id>" cursor as the other list
            # endpoints; legacy bare-ts cursors still work.
            c_ts, _, c_id = _decode_ts_cursor(cursor).partition("|")
            if c_id:
                sql += " AND (created_at < ? OR (created_at = ? AND id < ?))"
                params.extend([c_ts, c_ts, c_id])
            else:
                sql += " AND created_at < ?"
                params.append(c_ts)
        sql += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(limit + 1)
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        annotate_silenced(conn, ctx.tenant_id, ctx.user_id, rows)
        last = rows[limit - 1] if len(rows) > limit else None
        next_cursor = _encode_ts_cursor(last["created_at"], last["id"]) if last else None
        for row in rows:
            for key, value in row.items():
                if isinstance(value, datetime):
                    row[key] = iso_utc(value)
                elif isinstance(value, (dict, list)):
                    row[key] = json.dumps(value)
    return ok_response(request, {"items": rows[:limit], "next_cursor": next_cursor})


def _mark_all_notifications_read(request: Request, ctx: TenantContext = Depends(require_perm("notification:write"))):
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        cur = conn.execute(
            "UPDATE notifications SET read_at = ? WHERE tenant_id = ? AND user_id = ? AND read_at IS NULL",
            (now, ctx.tenant_id, ctx.user_id),
        )
        updated = cur.rowcount
    return ok_response(request, {"updated": updated, "read_at": now})


def _mark_notification_read(request: Request, notification_id: str, ctx: TenantContext = Depends(require_perm("notification:write"))):
    notification_id = require_uuid(notification_id, "notification_id")
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute(
            "SELECT id, read_at FROM notifications WHERE id = ? AND tenant_id = ? AND user_id = ?",
            (notification_id, ctx.tenant_id, ctx.user_id),
        ).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Notification not found")
        if row["read_at"]:
            # Already read: keep the original timestamp so repeat calls are idempotent.
            return ok_response(request, {"id": notification_id, "read_at": iso_utc(row["read_at"])})
        conn.execute("UPDATE notifications SET read_at = ? WHERE id = ? AND tenant_id = ?", (now, notification_id, ctx.tenant_id))
    return ok_response(request, {"id": notification_id, "read_at": now})


