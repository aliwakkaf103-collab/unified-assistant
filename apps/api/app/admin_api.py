"""Admin group: owner-only platform administration (invites, accounts, health, email log, Gmail send).

Extracted from main.py (main.py split, slice 18). Handlers are private;
register_admin() attaches them to the app. Dependencies come from app.* modules, never
from main (circular import). member_roles_api also imports _require_owner_allowlist
from here.
"""
from __future__ import annotations

import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from fastapi import BackgroundTasks, Depends, Query, Request

from app.db import db_session
from app.deps import ApiError, get_current_context, require_tier
from app.envelope import ok_response
from app.lockdown import allowed_emails
from app.readiness import llm_key_present, worker_heartbeat_age_seconds
from app.security import hash_token
from app.helpers import record_audit_event, require_uuid, utc_now
from app.services.transactional_mail import deliver_welcome_task as _deliver_welcome
from app.services.transactional_mail import record_mail_delivery as _record_mail_delivery
from contracts import GmailSendRequest, InviteCreateRequest
from domain import TenantContext

logger = logging.getLogger("a30.api")


def register_admin(app) -> None:
    app.post("/api/v1/admin/invites", status_code=201, summary="Create an invite code (owner only)", tags=["Admin"])(_create_invite)
    app.get("/api/v1/admin/invites", summary="List invite codes (owner only)", tags=["Admin"])(_list_invites)
    app.post("/api/v1/admin/invites/{invite_id}/revoke", summary="Revoke an invite code (owner only)", tags=["Admin"])(_revoke_invite)
    app.get("/api/v1/admin/accounts", summary="List registered accounts (lockdown allowlist only)", tags=["Admin"])(_list_accounts)
    app.get("/api/v1/admin/health", summary="Platform health snapshot (lockdown allowlist only)", tags=["Admin"])(_admin_health)
    app.get("/api/v1/admin/email-log", summary="Recent transactional email deliveries (lockdown allowlist only)", tags=["Admin"])(_admin_email_log)
    app.post("/api/v1/admin/email-log/retry-failed", summary="Re-queue failed retryable deliveries, max 20 per call (owner only)", tags=["Admin"])(_admin_email_retry_failed)
    app.delete("/api/v1/admin/accounts/{user_id}", summary="Delete an account and its memberships (lockdown allowlist only)", tags=["Admin"])(_admin_delete_account)
    app.post("/api/v1/admin/gmail/send", summary="Send an email via the owner's Gmail connection (lockdown allowlist only)", tags=["Admin"])(_admin_gmail_send)


def _require_owner_allowlist(conn: Any, user_id: str) -> None:
    """Platform-owner gate: only accounts on the lockdown allowlist, independent of the lockdown switch."""
    conn.set_user_context(str(user_id))
    me = conn.execute("SELECT email FROM users WHERE id = ?", (user_id,)).fetchone()
    if not me or me["email"].strip().lower() not in allowed_emails():
        raise ApiError(403, "POLICY_DENIED", "Owner account only")


def _create_invite(request: Request, body: InviteCreateRequest, ctx: TenantContext = Depends(require_tier("super_admin"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        _require_owner_allowlist(conn, ctx.user_id)
        raw_code = secrets.token_urlsafe(8)
        invite_id = str(uuid4())
        now = utc_now()
        expires_at = None
        if body.expires_in_hours:
            expires_at = (datetime.now(timezone.utc) + timedelta(hours=body.expires_in_hours)).isoformat().replace("+00:00", "Z")
        conn.execute(
            "INSERT INTO invite_codes (id, code_hash, note, max_uses, uses, expires_at, revoked_at, created_by, created_at, access_tier) VALUES (?, ?, ?, ?, 0, ?, NULL, ?, ?, ?)",
            (invite_id, hash_token(raw_code), body.note, body.max_uses, expires_at, ctx.user_id, now, body.access_tier),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="admin.invite_created",
            resource_type="invite_code",
            resource_id=invite_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(
        request,
        {"id": invite_id, "code": raw_code, "max_uses": body.max_uses, "expires_at": expires_at, "note": body.note, "created_at": now, "access_tier": body.access_tier},
        status_code=201,
    )


def _list_invites(request: Request, ctx: TenantContext = Depends(require_tier("super_admin"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        _require_owner_allowlist(conn, ctx.user_id)
        rows = conn.execute(
            "SELECT id, note, max_uses, uses, expires_at, revoked_at, created_at, access_tier FROM invite_codes ORDER BY created_at DESC LIMIT 100"
        ).fetchall()
    items = []
    now_iso = utc_now()
    for r in rows:
        d = dict(r)
        # P26: derived status so the UI can show why a code is dead.
        if d.get("revoked_at"):
            d["status"] = "revoked"
        elif d.get("expires_at") and str(d["expires_at"]) <= now_iso:
            d["status"] = "expired"
        elif int(d.get("uses") or 0) >= int(d.get("max_uses") or 1):
            d["status"] = "used_up"
        else:
            d["status"] = "active"
        items.append(d)
    return ok_response(request, {"items": items, "next_cursor": None})


def _revoke_invite(request: Request, invite_id: str, ctx: TenantContext = Depends(get_current_context)):
    invite_id = require_uuid(invite_id, "invite_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        _require_owner_allowlist(conn, ctx.user_id)
        now = utc_now()
        existing = conn.execute("SELECT id, revoked_at FROM invite_codes WHERE id = ?", (invite_id,)).fetchone()
        if not existing:
            raise ApiError(404, "NOT_FOUND", "Invite not found")
        if existing["revoked_at"]:
            # Already revoked: idempotent, no second audit event.
            return ok_response(request, {"id": invite_id, "revoked_at": str(existing["revoked_at"])})
        conn.execute("UPDATE invite_codes SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL", (now, invite_id))
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="invite.revoked",
            resource_type="invite_code",
            resource_id=invite_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": invite_id, "revoked_at": now})


def _list_accounts(request: Request, ctx: TenantContext = Depends(require_tier("super_admin"))):
    """Temporary audit endpoint: enumerates registered accounts so the owner can
    see exactly who exists on the platform. Reachable only by accounts on the
    lockdown allowlist — checked directly, not via the lockdown switch, so it
    stays owner-only even after the lockdown is lifted.
    """
    with db_session() as conn:
        conn.set_user_context(ctx.user_id)
        me = conn.execute("SELECT email FROM users WHERE id = ?", (ctx.user_id,)).fetchone()
        if not me or me["email"].strip().lower() not in allowed_emails():
            raise ApiError(403, "POLICY_DENIED", "Owner account only")
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT u.id, u.email, u.display_name, u.status, u.created_at,
                   t.slug AS tenant_slug, tm.role AS tenant_role
            FROM users u
            LEFT JOIN tenant_memberships tm ON tm.user_id = u.id AND tm.status = 'active'
            LEFT JOIN tenants t ON t.id = tm.tenant_id
            ORDER BY u.created_at ASC LIMIT 500
            """,
        ).fetchall()
    return ok_response(
        request,
        {
            "count": len(rows),
            "accounts": [dict(r) for r in rows],
        },
    )


def _safe_heartbeat_age() -> int | None:
    try:
        return worker_heartbeat_age_seconds()
    except Exception:
        return None  # Redis down must not break the owner health page


def _admin_health(request: Request, ctx: TenantContext = Depends(require_tier("super_admin"))):
    """Owner-only live health snapshot: task throughput, outbox backlog, account
    and message activity, worker liveness, and the running git commit. Same
    allowlist gate as /admin/accounts so it stays owner-only after lockdown is
    lifted. Aggregates per-tenant because tenant tables are RLS-scoped."""
    with db_session() as conn:
        conn.set_user_context(ctx.user_id)
        me = conn.execute("SELECT email FROM users WHERE id = ?", (ctx.user_id,)).fetchone()
        if not me or me["email"].strip().lower() not in allowed_emails():
            raise ApiError(403, "POLICY_DENIED", "Owner account only")
        tenant_ids = [str(r["id"]) for r in conn.execute("SELECT id FROM tenants WHERE status = 'active'").fetchall()]
        accounts = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()["cnt"]
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    by_status: dict[str, int] = {}
    completed_24h = 0
    failed_24h = 0
    msgs_24h = 0
    outbox_pending = 0
    audit_24h = 0
    last_completed: str | None = None
    for tid in tenant_ids:
        with db_session(tenant_id=tid) as conn:
            for r in conn.execute("SELECT status, COUNT(*) AS cnt FROM tasks GROUP BY status").fetchall():
                by_status[r["status"]] = by_status.get(r["status"], 0) + r["cnt"]
            completed_24h += conn.execute("SELECT COUNT(*) AS cnt FROM tasks WHERE status = 'completed' AND completed_at >= ?", (cutoff,)).fetchone()["cnt"]
            failed_24h += conn.execute("SELECT COUNT(*) AS cnt FROM tasks WHERE status IN ('failed', 'expired') AND updated_at >= ?", (cutoff,)).fetchone()["cnt"]
            ts = conn.execute("SELECT MAX(completed_at) AS ts FROM tasks WHERE status = 'completed'").fetchone()["ts"]
            if ts and (last_completed is None or str(ts) > str(last_completed)):
                last_completed = str(ts)
            msgs_24h += conn.execute("SELECT COUNT(*) AS cnt FROM messages WHERE created_at >= ?", (cutoff,)).fetchone()["cnt"]
            outbox_pending += conn.execute("SELECT COUNT(*) AS cnt FROM outbox_events WHERE published_at IS NULL").fetchone()["cnt"]
            audit_24h += conn.execute("SELECT COUNT(*) AS cnt FROM audit_events WHERE occurred_at >= ?", (cutoff,)).fetchone()["cnt"]
    return ok_response(
        request,
        {
            "status": "ok",
            "git_commit": (os.getenv("RENDER_GIT_COMMIT", "") or "")[:8] or None,
            "tenants_active": len(tenant_ids),
            "accounts": accounts,
            "tasks": {
                "by_status": by_status,
                "completed_24h": completed_24h,
                "failed_24h": failed_24h,
                "last_completed_at": last_completed,
            },
            "messages_24h": msgs_24h,
            "outbox_pending": outbox_pending,
            "audit_events_24h": audit_24h,
            # P27: same booleans/ages as /readyz (never a key), so the admin page needs one call.
            "worker_heartbeat_age_seconds": _safe_heartbeat_age(),
            "llm_key_present": llm_key_present(),
            "generated_at": utc_now(),
        },
    )


_EMAIL_LOG_STATUS_RE = r"^(sent|failed|retried)$"
_EMAIL_LOG_DATE_RE = r"^\d{4}-\d{2}-\d{2}$"
_EMAIL_RETRY_CAP = 20
_EMAIL_RETRYABLE_KINDS = ("welcome",)


def _require_owner_conn(conn: Any, ctx: TenantContext) -> None:
    conn.set_user_context(ctx.user_id)
    me = conn.execute("SELECT email FROM users WHERE id = ?", (ctx.user_id,)).fetchone()
    if not me or me["email"].strip().lower() not in allowed_emails():
        raise ApiError(403, "POLICY_DENIED", "Owner account only")


def _admin_email_log(
    request: Request,
    status: str | None = Query(default=None, pattern=_EMAIL_LOG_STATUS_RE),
    date_from: str | None = Query(default=None, pattern=_EMAIL_LOG_DATE_RE),
    date_to: str | None = Query(default=None, pattern=_EMAIL_LOG_DATE_RE),
    ctx: TenantContext = Depends(require_tier("super_admin")),
):
    """Owner-only log of transactional email attempts (channel, status, error).

    P25: optional status and inclusive UTC date range (YYYY-MM-DD) filters; newest 50.
    """
    sql = "SELECT id, recipient, kind, channel, status, error, created_at FROM mail_deliveries WHERE 1 = 1"
    params: list[Any] = []
    if status:
        sql += " AND status = ?"
        params.append(status)
    if date_from:
        sql += " AND created_at >= ?"
        params.append(date_from)
    if date_to:
        # Next-day exclusive bound keeps the whole end day without time-format assumptions.
        end = (datetime.strptime(date_to, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
        sql += " AND created_at < ?"
        params.append(end)
    sql += " ORDER BY created_at DESC LIMIT 50"
    with db_session() as conn:
        _require_owner_conn(conn, ctx)
        rows = conn.execute(sql, params).fetchall()
    return ok_response(request, {"count": len(rows), "deliveries": [dict(r) for r in rows]})


def _admin_email_retry_failed(request: Request, background_tasks: BackgroundTasks, ctx: TenantContext = Depends(get_current_context)):
    """P25: re-send failed welcome mails (the only kind whose content is reproducible).

    Login/registration codes are single-use and hashed, and composed mail bodies are
    not stored, so failed rows of those kinds are reported as skipped. A requeued row
    is marked 'retried' (never retried twice); the new attempt logs its own row.
    """
    queued: list[tuple[str, str, str]] = []
    skipped = 0
    with db_session() as conn:
        _require_owner_conn(conn, ctx)
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT id, recipient, kind FROM mail_deliveries WHERE status = 'failed' ORDER BY created_at ASC LIMIT ?",
                (_EMAIL_RETRY_CAP,),
            ).fetchall()
        ]
        for r in rows:
            if r["kind"] not in _EMAIL_RETRYABLE_KINDS:
                skipped += 1
                continue
            claimed = conn.execute("UPDATE mail_deliveries SET status = 'retried' WHERE id = ? AND status = 'failed'", (r["id"],))
            if getattr(claimed, "rowcount", 1) == 0:
                continue
            u = conn.execute("SELECT display_name FROM users WHERE lower(email) = ?", (str(r["recipient"]).strip().lower(),)).fetchone()
            queued.append((str(r["recipient"]), str((u["display_name"] if u else "") or ""), "A30"))
    for email, display_name, tenant_name in queued:
        background_tasks.add_task(_deliver_welcome, email, display_name, tenant_name)
    with db_session(tenant_id=ctx.tenant_id) as aconn:
        record_audit_event(
            aconn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="admin.email_log.retry_failed",
            resource_type="mail_deliveries",
            resource_id=None,
            outcome="success",
            metadata={"queued": len(queued), "skipped_not_retryable": skipped},
        )
    return ok_response(request, {"queued": len(queued), "skipped_not_retryable": skipped, "cap": _EMAIL_RETRY_CAP}, status_code=202)


def _admin_delete_account(request: Request, user_id: str, ctx: TenantContext = Depends(get_current_context)):
    """Owner-only account removal for probe/test cleanup. Refuses to delete an
    allowlisted (owner) account so the owner can never lock themselves out."""
    user_id = require_uuid(user_id, "user_id")
    with db_session() as conn:
        conn.set_user_context(ctx.user_id)
        me = conn.execute("SELECT email FROM users WHERE id = ?", (ctx.user_id,)).fetchone()
        if not me or me["email"].strip().lower() not in allowed_emails():
            raise ApiError(403, "POLICY_DENIED", "Owner account only")
        target = conn.execute("SELECT id, email FROM users WHERE id = ?", (user_id,)).fetchone()
        if not target:
            raise ApiError(404, "NOT_FOUND", "Account not found")
        if str(target["email"]).strip().lower() in allowed_emails():
            raise ApiError(409, "CONFLICT", "Cannot delete an owner-allowlisted account")
        if getattr(conn, "dialect", "") == "postgresql":
            from app.services.admin_purge import purge_user

            try:
                with db_session() as admin_conn:
                    purge_user(admin_conn, user_id, str(target["email"]))
            except Exception:
                # Audit rows are immutable, so a tenant with audit history cannot be hard-deleted.
                # Fall back to disabling the login and revoking its sessions.
                logger.warning("admin account purge blocked; disabling instead", exc_info=True)
                with db_session() as dis_conn:
                    dis_conn.execute("UPDATE users SET status = 'disabled' WHERE id = ?", (user_id,))
                    dis_conn.execute("DELETE FROM refresh_tokens WHERE user_id = ?", (user_id,))
                    dis_conn.execute("DELETE FROM email_login_codes WHERE email = ?", (str(target["email"]),))
                return ok_response(request, {"id": user_id, "email": target["email"], "deleted": False, "disabled": True})
        else:
            try:
                conn.execute("SAVEPOINT admin_delete_sp")
                conn.execute("DELETE FROM tenant_memberships WHERE user_id = ?", (user_id,))
                conn.execute("DELETE FROM notifications WHERE user_id = ?", (user_id,))
                conn.execute("DELETE FROM email_login_codes WHERE email = ?", (str(target["email"]),))
                conn.execute("DELETE FROM refresh_tokens WHERE user_id = ?", (user_id,))
                conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
                conn.execute("RELEASE SAVEPOINT admin_delete_sp")
            except Exception:
                # Rows owned by the user (tenants, projects, ...) block a hard delete: same fallback as PostgreSQL.
                logger.warning("admin account delete blocked by foreign keys; disabling instead", exc_info=True)
                conn.execute("ROLLBACK TO SAVEPOINT admin_delete_sp")
                conn.execute("RELEASE SAVEPOINT admin_delete_sp")
                conn.execute("UPDATE users SET status = 'disabled' WHERE id = ?", (user_id,))
                conn.execute("DELETE FROM refresh_tokens WHERE user_id = ?", (user_id,))
                conn.execute("DELETE FROM email_login_codes WHERE email = ?", (str(target["email"]),))
                return ok_response(request, {"id": user_id, "email": target["email"], "deleted": False, "disabled": True})
    return ok_response(request, {"id": user_id, "email": target["email"], "deleted": True})


def _admin_gmail_send(request: Request, body: GmailSendRequest, ctx: TenantContext = Depends(require_tier("super_admin"))):
    """Owner-only Gmail send through the verified tenant connection. Every
    attempt (sent/failed) is recorded in mail_deliveries. Used for the
    owner-approved sends; nothing sends without an explicit call."""
    from app.services.transactional_mail import _send_via_gmail_api, build_plain_message, gmail_connection_token, owner_gmail_token

    to_addr = body.to.strip()
    if not to_addr or "@" not in to_addr:
        raise ApiError(400, "VALIDATION_ERROR", "Valid recipient required")
    with db_session() as conn:
        conn.set_user_context(ctx.user_id)
        me = conn.execute("SELECT email FROM users WHERE id = ?", (ctx.user_id,)).fetchone()
        if not me or me["email"].strip().lower() not in allowed_emails():
            raise ApiError(403, "POLICY_DENIED", "Owner account only")
        sender = str(me["email"]).strip().lower()
        token = gmail_connection_token(conn) or owner_gmail_token()
        if not token:
            raise ApiError(409, "CONFLICT", "Gmail is not connected - complete the Google consent flow first")
        message = build_plain_message(sender, to_addr, body.subject.strip(), body.body)
        if not _send_via_gmail_api(token, message):
            _record_mail_delivery(conn, recipient=to_addr, kind="compose", channel="gmail", status="failed", error="gmail api rejected the send")
            raise ApiError(502, "UPSTREAM_ERROR", "Gmail API rejected the send")
        _record_mail_delivery(conn, recipient=to_addr, kind="compose", channel="gmail", status="sent")
    return ok_response(request, {"sent": True, "to": to_addr, "from": sender})

