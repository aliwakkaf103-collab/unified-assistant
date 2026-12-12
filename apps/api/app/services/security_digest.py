"""B10: weekly security digest generator.

Aggregates the last 7 days of security-relevant signals per tenant (SOC
incidents by severity, audit events by action family, failed mail deliveries)
into a plain-text digest and emails it to the owner through the transactional
cascade. Run from scripts/weekly_security_digest.py on a weekly cron.

Tenant-scoped sessions throughout (FORCE-RLS); LIKE filters parameterized.
Never raises: a digest run must be safe to schedule unattended.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from app.helpers import utc_after

logger = logging.getLogger("a30.digest")


def _safe_count(conn: Any, sql: str, params: tuple = ()) -> int:
    try:
        row = conn.execute(sql, params).fetchone()
        return int(row["cnt"]) if row else 0
    except Exception:
        return 0


def build_weekly_digest() -> dict[str, Any]:
    """Aggregate the last 7 days across all active tenants.

    Returns {"subject", "body", "stats"}; stats are per-section counters,
    useful for tests and the cron log line.
    """
    from app.db import db_session

    since = utc_after(hours=-24 * 7)
    stats = {
        "tenants": 0,
        "incidents_new": 0,
        "incidents_critical_high": 0,
        "audit_events": 0,
        "auth_failures": 0,
        "mail_failures": 0,
    }
    try:
        with db_session() as conn:
            tenant_ids = [str(r["id"]) for r in conn.execute("SELECT id FROM tenants WHERE status = 'active'").fetchall()]
    except Exception:
        logger.exception("security digest: tenant scan failed")
        tenant_ids = []
    stats["tenants"] = len(tenant_ids)

    for tid in tenant_ids:
        try:
            with db_session(tenant_id=tid) as conn:
                stats["incidents_new"] += _safe_count(
                    conn, "SELECT COUNT(*) AS cnt FROM security_incidents WHERE tenant_id = ? AND created_at >= ?", (tid, since)
                )
                stats["incidents_critical_high"] += _safe_count(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM security_incidents WHERE tenant_id = ? AND created_at >= ? AND severity IN ('high', 'critical')",
                    (tid, since),
                )
                stats["audit_events"] += _safe_count(
                    conn, "SELECT COUNT(*) AS cnt FROM audit_events WHERE tenant_id = ? AND occurred_at >= ?", (tid, since)
                )
                stats["auth_failures"] += _safe_count(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM audit_events WHERE tenant_id = ? AND occurred_at >= ? AND action LIKE ? AND outcome != 'success'",
                    (tid, since, "auth.%"),
                )
        except Exception:
            logger.exception("security digest: tenant %s aggregation failed", tid)

    # mail_deliveries is not tenant-scoped (owner-level log table).
    try:
        with db_session() as conn:
            stats["mail_failures"] += _safe_count(
                conn, "SELECT COUNT(*) AS cnt FROM mail_deliveries WHERE status = 'failed' AND created_at >= ?", (since,)
            )
    except Exception:
        logger.exception("security digest: mail aggregation failed")

    subject = "A30 weekly security digest"
    body = (
        "A30 weekly security digest (last 7 days)\n"
        "==========================================\n\n"
        f"Active tenants: {stats['tenants']}\n"
        f"New SOC incidents: {stats['incidents_new']} "
        f"(high/critical: {stats['incidents_critical_high']})\n"
        f"Audit events: {stats['audit_events']}\n"
        f"Failed auth events: {stats['auth_failures']}\n"
        f"Failed transactional mails: {stats['mail_failures']}\n\n"
        "Review the SOC dashboard for incident details and the email log for mail failures.\n"
    )
    return {"subject": subject, "body": body, "stats": stats}


def send_weekly_digest(*, recipient: str | None = None) -> dict[str, Any]:
    """Build the digest and mail it to the owner. Returns digest + channel."""
    from app.db import db_session
    from app.services.transactional_mail import _send_with_channels, build_plain_message

    to = (recipient or os.getenv("A30_DIGEST_TO") or os.getenv("A30_MAIL_FROM") or "").strip()
    if not to:
        return {**build_weekly_digest(), "recipient": "", "channel": "none", "error": "no recipient: set A30_DIGEST_TO or A30_MAIL_FROM"}
    digest = build_weekly_digest()
    channel = "none"
    error: str | None = None
    try:
        with db_session() as conn:
            channel = _send_with_channels(
                conn,
                recipient=to,
                kind="security_digest",
                build_message=lambda sender: build_plain_message(sender, to, digest["subject"], digest["body"]),
                strict=False,
                log_context="weekly digest body logged",
            )
            try:
                from uuid import uuid4

                from app.helpers import utc_now

                conn.execute(
                    "INSERT INTO mail_deliveries (id, recipient, kind, channel, status, error, created_at) VALUES (?, ?, 'security_digest', ?, 'sent', NULL, ?)",
                    (str(uuid4()), to, channel, utc_now()),
                )
            except Exception:
                logger.warning("security digest delivery log failed", exc_info=True)
    except Exception as exc:  # rate guard or unexpected failure
        error = str(exc)
        logger.exception("security digest send failed")
    return {**digest, "recipient": to, "channel": channel, "error": error}
