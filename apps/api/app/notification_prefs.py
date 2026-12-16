"""P04: per-user, per-type notification on/off preferences.

GET/PUT /api/v1/notifications/preferences. The notification creators (worker task
completion, Gmail token maintenance) call notification_enabled() before inserting.
Default is ON: a type with no stored row is enabled. Kept out of main.py on purpose.
"""
from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel, Field

from app.db import db_session, utc_now
from app.deps import ApiError, TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import record_audit_event

# notification_type values that the platform creates today.
NOTIFICATION_TYPES: tuple[str, ...] = ("task", "gmail_token_maintenance", "monitor_stuck_tasks", "monitor_site_down", "monitor_backup")


def notification_enabled(conn: Any, *, tenant_id: str, user_id: str, notification_type: str) -> bool:
    """False only when the user explicitly switched this type off. Unknown types and missing rows are ON."""
    row = conn.execute(
        "SELECT enabled FROM notification_prefs WHERE tenant_id = ? AND user_id = ? AND notification_type = ?",
        (tenant_id, user_id, notification_type),
    ).fetchone()
    if row is None:
        return True
    return int(row["enabled"]) != 0


def _read_all(conn: Any, tenant_id: str, user_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT notification_type, enabled FROM notification_prefs WHERE tenant_id = ? AND user_id = ?",
        (tenant_id, user_id),
    ).fetchall()
    stored = {str(r["notification_type"]): int(r["enabled"]) != 0 for r in rows}
    return [{"type": t, "enabled": stored.get(t, True)} for t in NOTIFICATION_TYPES]


class NotificationPrefsBody(BaseModel):
    # {"task": false, "gmail_token_maintenance": true}; only listed types change.
    preferences: dict[str, bool] = Field(min_length=1, max_length=len(NOTIFICATION_TYPES))


def get_prefs(request: Request, ctx: TenantContext = Depends(require_perm("notification:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        items = _read_all(conn, ctx.tenant_id, ctx.user_id)
    return ok_response(request, {"items": items})


def put_prefs(request: Request, body: NotificationPrefsBody, ctx: TenantContext = Depends(require_perm("notification:write"))):
    unknown = sorted(k for k in body.preferences if k not in NOTIFICATION_TYPES)
    if unknown:
        raise ApiError(400, "VALIDATION_ERROR", f"Unknown notification type: {', '.join(unknown)}")
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        for ntype, enabled in body.preferences.items():
            conn.execute(
                """
                INSERT INTO notification_prefs (tenant_id, user_id, notification_type, enabled, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT (tenant_id, user_id, notification_type)
                DO UPDATE SET enabled = excluded.enabled, updated_at = excluded.updated_at
                """,
                (ctx.tenant_id, ctx.user_id, ntype, 1 if enabled else 0, now),
            )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="notification.prefs.update",
            resource_type="notification_prefs",
            resource_id=None,
            outcome="success",
            correlation_id=ctx.correlation_id,
            metadata={"preferences": {k: bool(v) for k, v in body.preferences.items()}},
        )
        items = _read_all(conn, ctx.tenant_id, ctx.user_id)
    return ok_response(request, {"items": items})


def register_notification_prefs(app: FastAPI) -> None:
    app.get("/api/v1/notifications/preferences", summary="Get notification preferences", tags=["Notifications"])(get_prefs)
    app.put("/api/v1/notifications/preferences", summary="Set notification preferences", tags=["Notifications"])(put_prefs)
