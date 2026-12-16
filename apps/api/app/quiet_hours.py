"""M8: per-user quiet hours for notifications.

Stored in user_settings (no migration): quiet_enabled "1"/"0", quiet_start / quiet_end "HH:MM" (24 h),
quiet_tz an IANA zone name. A notification created inside the window is still stored (nothing is lost)
but carries payload.quiet = true; the list endpoint reports it as silenced while the window is open, and
the web bell does not count silenced items, so nothing nags at night. Overnight windows (22:00 to 07:00)
and DST are handled through zoneinfo. Kept out of main.py on purpose.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel

from app.db import db_session, utc_now
from app.deps import ApiError, TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import record_audit_event

KEYS = ("quiet_enabled", "quiet_start", "quiet_end", "quiet_tz")
DEFAULTS = {"enabled": False, "start": "22:00", "end": "07:00", "tz": "UTC"}
_HHMM = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def valid_zone(name: str) -> bool:
    try:
        ZoneInfo(name)
        return True
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return False


def in_window(now_utc: datetime, *, start: str, end: str, tz: str) -> bool:
    """True when now (converted to tz) is in [start, end); an overnight window wraps past midnight."""
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    try:
        local = now_utc.astimezone(ZoneInfo(tz))
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return False
    cur = local.hour * 60 + local.minute
    s, e = _minutes(start), _minutes(end)
    if s == e:
        return False
    return s <= cur < e if s < e else (cur >= s or cur < e)


def read_settings(conn: Any, tenant_id: str, user_id: str) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT key, value FROM user_settings WHERE tenant_id = ? AND user_id = ? AND key IN (?, ?, ?, ?)",
        (tenant_id, user_id, *KEYS),
    ).fetchall()
    stored = {str(r["key"]): str(r["value"]) for r in rows}
    return {
        "enabled": stored.get("quiet_enabled", "0") == "1",
        "start": stored.get("quiet_start", DEFAULTS["start"]),
        "end": stored.get("quiet_end", DEFAULTS["end"]),
        "tz": stored.get("quiet_tz", DEFAULTS["tz"]),
    }


def is_quiet_now(settings: dict[str, Any], now_utc: datetime | None = None) -> bool:
    if not settings["enabled"]:
        return False
    return in_window(now_utc or datetime.now(timezone.utc), start=settings["start"], end=settings["end"], tz=settings["tz"])


def quiet_now(conn: Any, *, tenant_id: str, user_id: str, now_utc: datetime | None = None) -> bool:
    """For notification creators: True when this user is inside their quiet window. Never raises."""
    try:
        return is_quiet_now(read_settings(conn, tenant_id, user_id), now_utc)
    except Exception:
        return False


def annotate_silenced(conn: Any, tenant_id: str, user_id: str, rows: list[dict[str, Any]], now_utc: datetime | None = None) -> list[dict[str, Any]]:
    """Add silenced=true to unread rows flagged payload.quiet while the user's window is still open."""
    active = quiet_now(conn, tenant_id=tenant_id, user_id=user_id, now_utc=now_utc)
    for row in rows:
        flagged = False
        if active and not row.get("read_at"):
            payload = row.get("payload")
            if isinstance(payload, str):
                try:
                    payload = json.loads(payload or "{}")
                except ValueError:
                    payload = None
            flagged = bool(isinstance(payload, dict) and payload.get("quiet"))
        row["silenced"] = flagged
    return rows


class QuietHoursBody(BaseModel):
    enabled: bool
    start: str
    end: str
    tz: str


def get_quiet(request: Request, ctx: TenantContext = Depends(require_perm("notification:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        data = read_settings(conn, ctx.tenant_id, ctx.user_id)
    return ok_response(request, {**data, "active_now": is_quiet_now(data)})


def put_quiet(request: Request, body: QuietHoursBody, ctx: TenantContext = Depends(require_perm("notification:write"))):
    if not _HHMM.match(body.start) or not _HHMM.match(body.end):
        raise ApiError(400, "VALIDATION_ERROR", "start and end must be HH:MM in 24-hour time")
    if body.start == body.end:
        raise ApiError(400, "VALIDATION_ERROR", "start and end must differ")
    if not valid_zone(body.tz):
        raise ApiError(400, "VALIDATION_ERROR", "tz must be an IANA time zone name such as Asia/Damascus")
    now = utc_now()
    values = {"quiet_enabled": "1" if body.enabled else "0", "quiet_start": body.start, "quiet_end": body.end, "quiet_tz": body.tz}
    with db_session(tenant_id=ctx.tenant_id) as conn:
        for key, value in values.items():
            conn.execute(
                """INSERT INTO user_settings (user_id, tenant_id, key, value, updated_at) VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT (user_id, key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at""",
                (ctx.user_id, ctx.tenant_id, key, value, now),
            )
        record_audit_event(
            conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="notification.quiet_hours.update",
            resource_type="user", resource_id=ctx.user_id, outcome="success", correlation_id=ctx.correlation_id,
            metadata={"enabled": body.enabled, "start": body.start, "end": body.end, "tz": body.tz},
        )
        data = read_settings(conn, ctx.tenant_id, ctx.user_id)
    return ok_response(request, {**data, "active_now": is_quiet_now(data)})


def register_quiet_hours(app: FastAPI) -> None:
    app.get("/api/v1/notifications/quiet-hours", summary="Get my notification quiet hours", tags=["Notifications"])(get_quiet)
    app.put("/api/v1/notifications/quiet-hours", summary="Set my notification quiet hours", tags=["Notifications"])(put_quiet)
