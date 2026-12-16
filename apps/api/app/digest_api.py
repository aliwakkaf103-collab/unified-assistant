"""P03: daily digest as an in-app notification.

One POST (the app calls it on first open of the day) creates at most one
notification per user per UTC day: tasks completed today + approvals still
pending. Repeat calls the same day return the existing digest instead of
duplicating it; users who disabled the daily_digest type in notification
prefs get created=false and nothing is written. In-app only - no email, no
push.
"""
from __future__ import annotations

import json
from uuid import uuid4

from fastapi import Depends, FastAPI, Request

from app.db import db_session
from app.deps import TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import json_param, utc_now

# P03 digest copy, per the user's server-persisted pref_lang (W29). English is
# the default and is byte-identical to the pre-i18n strings; the Arabic wording
# is a Levantine-voice placeholder pending the owner's review (docs/AR_WAVE678_WORDING.md).
_DIGEST_STRINGS = {
    "en": {"title": "Daily digest", "body": "{tasks} tasks completed today, {approvals} approvals pending."},
    "ar": {"title": "ملخص اليوم", "body": "خلصت {tasks} مهمة اليوم، وفي {approvals} موافقة بانتظارك."},
}


def register_digest(app: FastAPI) -> None:
    @app.post("/api/v1/digest/daily", summary="Create (or return) today's digest notification (P03)", tags=["Notifications"])
    def daily_digest(request: Request, ctx: TenantContext = Depends(require_perm("notification:read"))):
        today = utc_now()[:10]  # UTC date; per-user local day needs a stored timezone, which we do not have yet.
        with db_session(tenant_id=ctx.tenant_id) as conn:
            pref = conn.execute(
                "SELECT enabled FROM notification_prefs WHERE tenant_id = ? AND user_id = ? AND notification_type = 'daily_digest'",
                (ctx.tenant_id, ctx.user_id),
            ).fetchone()
            if pref is not None and not int(pref["enabled"]):
                return ok_response(request, {"created": False, "reason": "disabled", "digest_date": today})
            existing = conn.execute(
                """SELECT id, title, body, payload, created_at FROM notifications
                   WHERE tenant_id = ? AND user_id = ? AND notification_type = 'daily_digest'
                     AND CAST(payload AS TEXT) LIKE ? LIMIT 1""",
                (ctx.tenant_id, ctx.user_id, f'%"digest_date": "{today}"%'),
            ).fetchone()
            if existing is not None:
                return ok_response(request, {
                    "created": False, "reason": "already_sent", "digest_date": today,
                    "notification": {"id": str(existing["id"]), "title": str(existing["title"]), "body": str(existing["body"]), "created_at": str(existing["created_at"])},
                })
            tasks_done = int(conn.execute(
                "SELECT count(*) AS n FROM tasks WHERE tenant_id = ? AND status = 'completed' AND updated_at >= ?",
                (ctx.tenant_id, today),
            ).fetchone()["n"])
            approvals_pending = int(conn.execute(
                "SELECT count(*) AS n FROM approval_requests WHERE tenant_id = ? AND status = 'pending'",
                (ctx.tenant_id,),
            ).fetchone()["n"])
            lang_row = conn.execute(
                "SELECT value FROM user_settings WHERE tenant_id = ? AND user_id = ? AND key = 'pref_lang'",
                (ctx.tenant_id, ctx.user_id),
            ).fetchone()
            lang = str(lang_row["value"]) if lang_row is not None else "en"
            strings = _DIGEST_STRINGS.get(lang, _DIGEST_STRINGS["en"])
            title = strings["title"]
            body = strings["body"].format(tasks=tasks_done, approvals=approvals_pending)
            notif_id = str(uuid4())
            now = utc_now()
            conn.execute(
                """INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, body, payload, read_at, created_at)
                   VALUES (?, ?, ?, 'daily_digest', ?, ?, ?, NULL, ?)""",
                (notif_id, ctx.tenant_id, ctx.user_id, title, body, json_param({"digest_date": today, "tasks_completed": tasks_done, "approvals_pending": approvals_pending}), now),
            )
        return ok_response(request, {
            "created": True, "digest_date": today, "tasks_completed": tasks_done, "approvals_pending": approvals_pending,
            "notification": {"id": notif_id, "title": title, "body": body, "created_at": now},
        }, status_code=201)
