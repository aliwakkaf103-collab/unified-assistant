"""M8 relevance measurement: is a notification type worth sending? Read-only, per user, no migration.

For each notification type over the last N days: sent, read, ignored (still unread after IGNORE_AFTER_HOURS),
pending (unread but still young), read_rate = read / (read + ignored), and median minutes to read.
suggest_mute is advice only (enough settled samples and a very low read rate); nothing is muted automatically.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Any

from fastapi import Depends, FastAPI, Query, Request

from app.db import db_session
from app.deps import TenantContext, require_perm
from app.envelope import ok_response

IGNORE_AFTER_HOURS = 24
MIN_SETTLED_FOR_ADVICE = 10
MUTE_BELOW_READ_RATE = 0.10


def _dt(v: Any) -> datetime | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def compute_relevance(rows: list[dict[str, Any]], now_utc: datetime) -> list[dict[str, Any]]:
    """rows: dicts with notification_type, created_at, read_at. Pure, so it is easy to test."""
    by: dict[str, dict[str, Any]] = {}
    for r in rows:
        created = _dt(r.get("created_at"))
        if created is None:
            continue
        s = by.setdefault(str(r["notification_type"]), {"sent": 0, "read": 0, "ignored": 0, "pending": 0, "lat": []})
        s["sent"] += 1
        read = _dt(r.get("read_at"))
        if read is not None:
            s["read"] += 1
            s["lat"].append(max(0.0, (read - created).total_seconds() / 60.0))
        elif now_utc - created >= timedelta(hours=IGNORE_AFTER_HOURS):
            s["ignored"] += 1
        else:
            s["pending"] += 1
    out = []
    for t, s in sorted(by.items()):
        settled = s["read"] + s["ignored"]
        rate = round(s["read"] / settled, 3) if settled else None
        out.append({
            "type": t, "sent": s["sent"], "read": s["read"], "ignored": s["ignored"], "pending": s["pending"],
            "read_rate": rate,
            "median_minutes_to_read": round(median(s["lat"]), 1) if s["lat"] else None,
            "suggest_mute": bool(settled >= MIN_SETTLED_FOR_ADVICE and rate is not None and rate < MUTE_BELOW_READ_RATE),
        })
    return out


def get_relevance(request: Request, days: int = Query(default=30, ge=1, le=365), ctx: TenantContext = Depends(require_perm("notification:read"))):
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = [
            dict(r) for r in conn.execute(
                "SELECT notification_type, created_at, read_at FROM notifications WHERE tenant_id = ? AND user_id = ? ORDER BY created_at DESC LIMIT 5000",
                (ctx.tenant_id, ctx.user_id),
            ).fetchall()
        ]
    rows = [r for r in rows if (d := _dt(r["created_at"])) is not None and d >= since]
    return ok_response(request, {"days": days, "ignore_after_hours": IGNORE_AFTER_HOURS, "items": compute_relevance(rows, now)})


def register_notification_relevance(app: FastAPI) -> None:
    app.get("/api/v1/notifications/relevance", summary="Read rate per notification type", tags=["Notifications"])(get_relevance)
