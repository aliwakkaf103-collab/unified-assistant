"""G01: Gmail token maintenance job + expiry alert.

Google OAuth consent in "Testing" mode expires refresh tokens after 7 days, so
the owner's gmail.send connection silently dies and transactional mail falls
over. This job (run from scripts/gmail_token_maintenance.py on a schedule)
walks every live google oauth token:

- access token expired + refresh token present -> refresh now (reuses the
  transactional_mail refresh path) so the next send does not hit a 401;
- access token expiring within A30_GMAIL_EXPIRY_WARN_DAYS (default 2), or a
  refresh that just failed -> one notification per day to the token owner's
  inbox (deduped on payload.maintenance_date) telling them to reconnect.

Never raises: a maintenance run must be safe to schedule unattended.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from app.helpers import utc_now

logger = logging.getLogger("a30.mail.maintenance")

_WARN_DAYS_DEFAULT = 2
_CONSENT_DAYS = 7  # Google OAuth consent in Testing mode


def _warn_days() -> int:
    import os

    try:
        return max(0, int(os.getenv("A30_GMAIL_EXPIRY_WARN_DAYS", "").strip() or _WARN_DAYS_DEFAULT))
    except ValueError:
        return _WARN_DAYS_DEFAULT


def _days_until(ts: Any) -> float | None:
    """Days until a DB timestamp (datetime on PG, ISO text on SQLite); None if unparseable."""
    if ts is None:
        return None
    if isinstance(ts, datetime):
        dt = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
    else:
        try:
            dt = datetime.fromisoformat(str(ts).strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
    return (dt - datetime.now(timezone.utc)).total_seconds() / 86400


def _notify_once_daily(conn: Any, *, user_id: str, tenant_id: str, title: str, body: str, kind: str) -> bool:
    """Insert a notification unless an identical one already went out today or the user turned this type off."""
    from app.notification_prefs import notification_enabled

    if not notification_enabled(conn, tenant_id=tenant_id, user_id=user_id, notification_type="gmail_token_maintenance"):
        return False
    today = utc_now()[:10]
    existing = conn.execute(
        """
        SELECT id FROM notifications
        WHERE user_id = ? AND notification_type = 'gmail_token_maintenance'
          AND CAST(payload AS TEXT) LIKE ? AND created_at >= ?
        LIMIT 1
        """,
        (user_id, f'%"kind": "{kind}"%', today),
    ).fetchone()
    if existing:
        return False
    import json as _json

    from app.quiet_hours import quiet_now

    extra = {"quiet": True} if quiet_now(conn, tenant_id=tenant_id, user_id=user_id) else {}
    conn.execute(
        """
        INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, body, payload, read_at, created_at)
        VALUES (?, ?, ?, 'gmail_token_maintenance', ?, ?, ?, NULL, ?)
        """,
        (str(uuid4()), tenant_id, user_id, title, body, _json.dumps({"kind": kind, "maintenance_date": today, **extra}), utc_now()),
    )
    return True


def run_gmail_token_maintenance(*, warn_days: int | None = None) -> dict[str, int]:
    """One maintenance pass over all live Google tokens. Returns counters."""
    from app.db import db_session
    from app.services.transactional_mail import _refresh_gmail_token

    stats = {"scanned": 0, "refreshed": 0, "refresh_failed": 0, "expiry_alerts": 0, "failure_alerts": 0}
    threshold = warn_days if warn_days is not None else _warn_days()
    # oauth_tokens is FORCE-RLS: scan per tenant inside a tenant-scoped session
    # (a bare session sees zero rows on PG).
    rows: list[Any] = []
    try:
        with db_session() as conn:
            tenant_ids = [str(r["id"]) for r in conn.execute("SELECT id FROM tenants WHERE status = 'active'").fetchall()]
        for tid in tenant_ids:
            try:
                with db_session(tenant_id=tid) as tconn:
                    rows.extend(
                        tconn.execute(
                            """
                            SELECT id, tenant_id, user_id, access_token_enc, refresh_token_enc, expires_at, created_at
                            FROM oauth_tokens
                            WHERE provider = 'google' AND revoked_at IS NULL AND CAST(scopes AS TEXT) LIKE ?
                            """,
                            ("%gmail.send%",),
                        ).fetchall()
                    )
            except Exception:
                logger.exception("gmail token maintenance: tenant scan failed")
    except Exception:
        logger.exception("gmail token maintenance: token scan failed")
        return stats

    seen: set[str] = set()
    for row in rows:
        if str(row["id"]) in seen:
            continue
        seen.add(str(row["id"]))
        stats["scanned"] += 1
        days = _days_until(row["expires_at"] if "expires_at" in row.keys() else None)
        expired = days is not None and days <= 0
        consent_age = _days_until(row["created_at"] if "created_at" in row.keys() else None)
        consent_left = None if consent_age is None else _CONSENT_DAYS + consent_age  # consent_age is negative
        refresh_ok: bool | None = None
        try:
            with db_session(tenant_id=str(row["tenant_id"])) as conn:
                if expired and row["refresh_token_enc"]:
                    if _refresh_gmail_token(conn, row):
                        stats["refreshed"] += 1
                        refresh_ok = True
                    else:
                        refresh_ok = False
                        stats["refresh_failed"] += 1
                if refresh_ok is False:
                    if _notify_once_daily(
                        conn,
                        user_id=str(row["user_id"]),
                        tenant_id=str(row["tenant_id"]),
                        title="Gmail connection needs re-authentication",
                        body=(
                            "Your Gmail connection expired and could not be refreshed automatically. "
                            "Transactional mail (sign-in codes, password resets) will fail until you reconnect "
                            "Google from the integrations page."
                        ),
                        kind="refresh_failed",
                    ):
                        stats["failure_alerts"] += 1
                no_refresh_token = expired and not row["refresh_token_enc"]
                if refresh_ok is not False and (no_refresh_token or (consent_left is not None and consent_left <= threshold)):
                    # The short-lived access token renews itself; what really runs out is the
                    # refresh token (7 days in Google "Testing" consent mode). Warn on that.
                    if _notify_once_daily(
                        conn,
                        user_id=str(row["user_id"]),
                        tenant_id=str(row["tenant_id"]),
                        title="Gmail connection expiring soon",
                        body=(
                            f"Your Google consent for Gmail expires in ~{max(0, int(consent_left if consent_left is not None else 0))} day(s). "
                            "Reconnect Google from the integrations page to keep sign-in code emails working."
                        ),
                        kind="expiry_warning",
                    ):
                        stats["expiry_alerts"] += 1
        except Exception:
            logger.exception("gmail token maintenance: row %s failed", row["id"])
    return stats
