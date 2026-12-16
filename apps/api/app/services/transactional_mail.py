"""Transactional mail routing for A30.

Requirement: platform mail must originate from the owner's address,
configured with A30_MAIL_FROM (there is no built-in default). Render's
free tier blocks outbound SMTP ports, so the primary path is the Gmail API
(HTTPS) through his OAuth connection with the gmail.send scope. Until that
connection exists, SMTP env config is honored (works off-Render and on paid
tiers), and development falls back to logging the code so the flow stays
testable end to end.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import urllib.request
from email.message import EmailMessage
from typing import Any

from app.helpers import is_past, utc_after, utc_now

logger = logging.getLogger("a30.mail")

GMAIL_SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"


def _build_login_code_message(sender: str, recipient: str, display_name: str, code: str, purpose: str = "login") -> EmailMessage:
    from app.services.mail_templates import render_template

    rendered = render_template(
        "login_code", display_name=display_name, code=code, purpose=purpose
    )
    message = EmailMessage()
    message["Subject"] = rendered.subject
    message["From"] = sender
    message["To"] = recipient
    message.set_content(rendered.body)
    return message


GMAIL_TOKEN_URL = "https://oauth2.googleapis.com/token"


def _refresh_gmail_token(conn: Any, row: Any) -> str | None:
    """Exchange the stored refresh token for a fresh access token and persist it."""
    import os

    from app.helpers import utc_after, utc_now
    from app.services.crypto_vault import decrypt_secret, encrypt_secret

    refresh_token = decrypt_secret(row["refresh_token_enc"])
    client_id = os.getenv("GOOGLE_OAUTH_CLIENT_ID", "")
    client_secret = os.getenv("GOOGLE_OAUTH_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        logger.error("gmail token refresh blocked: GOOGLE_OAUTH_CLIENT_ID/SECRET not configured")
        return None
    body = urllib.parse.urlencode(
        {
            "grant_type": "refresh_token",
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
        }
    ).encode()
    req = urllib.request.Request(
        GMAIL_TOKEN_URL, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"}
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310 - fixed Google host  # nosec B310 - fixed https host constant, no user-supplied scheme or host
            payload = json.loads(resp.read().decode())
    except Exception:
        logger.exception("gmail token refresh request failed")
        return None
    access_token = payload.get("access_token")
    if not access_token:
        logger.error("gmail token refresh returned no access_token")
        return None
    now = utc_now()
    conn.execute(
        "UPDATE oauth_tokens SET access_token_enc = ?, expires_at = ?, rotated_at = ? WHERE id = ?",
        (
            encrypt_secret(access_token),
            utc_after(seconds=int(payload.get("expires_in", 3600))),
            now,
            row["id"],
        ),
    )
    return access_token


def _gmail_connection_token(conn: Any, force_refresh: bool = False) -> str | None:
    """Access token of the platform owner's Gmail send connection, when present.

    The connection is the tenant-level OAuth integration for provider 'google'
    whose scopes include gmail.send. Tokens live encrypted in the vault table;
    an expired access token is refreshed here when a refresh token exists.
    """
    from app.helpers import utc_now
    from app.services.crypto_vault import decrypt_secret

    try:
        row = conn.execute(
            """
            SELECT ot.id, ot.access_token_enc, ot.refresh_token_enc, ot.expires_at
            FROM oauth_tokens ot
            WHERE ot.provider = 'google' AND ot.revoked_at IS NULL AND CAST(ot.scopes AS TEXT) LIKE ?
            ORDER BY ot.created_at DESC LIMIT 1
            """,
            ("%gmail.send%",),
        ).fetchone()
    except Exception:
        return None
    if not row:
        return None
    try:
        expires_at = row["expires_at"] if "expires_at" in row.keys() else None
    except Exception:
        expires_at = None
    if force_refresh and row["refresh_token_enc"]:
        return _refresh_gmail_token(conn, row)
    if expires_at and is_past(expires_at):
        if row["refresh_token_enc"]:
            return _refresh_gmail_token(conn, row)
        logger.error("gmail access token expired and no refresh token stored")
        return None
    try:
        return decrypt_secret(row["access_token_enc"])
    except Exception:
        logger.warning("gmail send token could not be decrypted")
        return None


def owner_gmail_token(force_refresh: bool = False) -> str | None:
    """Owner's Gmail send token, looked up under the owner's tenant context.

    oauth_tokens is FORCE-RLS: a plain session sees no rows, so a bare query
    silently found no connection on PG. Resolve the sender's user, then their
    tenant, and query inside a tenant-scoped session.
    """
    from app.db import db_session

    sender = os.getenv("A30_MAIL_FROM", "").strip().lower()
    if not sender:
        return None
    try:
        with db_session() as c:
            u = c.execute("SELECT id FROM users WHERE lower(email) = ?", (sender,)).fetchone()
            if not u:
                return None
            c.set_user_context(str(u["id"]))
            m = c.execute(
                "SELECT tenant_id FROM tenant_memberships WHERE user_id = ? AND status = 'active' ORDER BY created_at LIMIT 1",
                (str(u["id"]),),
            ).fetchone()
            if not m:
                return None
            tenant_id = str(m["tenant_id"])
        with db_session(tenant_id=tenant_id) as c2:
            return _gmail_connection_token(c2, force_refresh=force_refresh)
    except Exception:
        logger.exception("owner gmail token lookup failed")
        return None


def build_plain_message(sender: str, recipient: str, subject: str, body: str) -> EmailMessage:
    """General-purpose plain-text message (compose + the owner-approved sends)."""
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)
    return message


def gmail_connection_token(conn: Any) -> str | None:
    """Public wrapper around the owner Gmail send connection lookup."""
    return _gmail_connection_token(conn)


def _send_via_gmail_api(access_token: str, message: EmailMessage) -> bool:
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
    body = json.dumps({"raw": raw}).encode()
    req = urllib.request.Request(
        GMAIL_SEND_URL,
        data=body,
        headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310 - fixed Google host  # nosec B310 - fixed https host constant, no user-supplied scheme or host
            return 200 <= resp.status < 300
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode()).get("error", {})
            reason = f"{detail.get('status')}: {str(detail.get('message'))[:300]}"
        except Exception:
            reason = "unparseable error body"
        logger.error("gmail api send failed: http %s %s", exc.code, reason)
        return False
    except Exception:
        logger.exception("gmail api send failed")
        return False


class MailRateLimitedError(RuntimeError):
    """Raised when the mail rate guard (G04) refuses a send."""


def _env_int(name: str, default: int) -> int:
    try:
        return max(0, int(os.getenv(name, "").strip() or default))
    except ValueError:
        return default


def _retry_delays() -> list[float]:
    """Backoff schedule (seconds) before each retry, env-tunable (G09).

    A30_MAIL_RETRY_ATTEMPTS (default 3 total tries) and
    A30_MAIL_RETRY_BASE_DELAY (default 1.0s, doubling per retry).
    """
    attempts = max(1, _env_int("A30_MAIL_RETRY_ATTEMPTS", 3))
    try:
        base = float(os.getenv("A30_MAIL_RETRY_BASE_DELAY", "1.0") or 1.0)
    except ValueError:
        base = 1.0  # a malformed env value must not break sign-in / reset mail
    if not (0.0 <= base < float("inf")):  # also rejects nan/inf/negative
        base = 1.0
    return [base * (2 ** i) for i in range(attempts - 1)]


def send_with_retry(send_fn: Any, *, sleep: Any = None) -> bool:
    """Run send_fn() with backoff retries (G09). send_fn returns True/False.

    Retries cover transient Gmail API 5xx/network failures (the send helpers
    already collapse those to False); permanent failures exhaust quickly.
    """
    import time

    sleeper = sleep if sleep is not None else time.sleep
    if send_fn():
        return True
    for delay in _retry_delays():
        logger.warning("mail send failed; retrying in %.1fs", delay)
        sleeper(delay)
        if send_fn():
            return True
    return False


def check_mail_rate_guard(conn: Any, *, recipient: str, kind: str) -> None:
    """Defense-in-depth send throttle at the mail layer (G04).

    The HTTP endpoints have their own limiters; this guard caps actual sends
    recorded in mail_deliveries so a bug or a new call path cannot turn the
    owner's Gmail connection into a spam cannon and get it suspended.
    Limits (per rolling hour, env-tunable, 0 disables a dimension):
      A30_MAIL_RATE_PER_RECIPIENT_HOUR (default 10) across all kinds
      A30_MAIL_RATE_PER_KIND_HOUR      (default 5)  for one kind to one recipient
    Raises MailRateLimitedError when over the limit. Never raises on lookup
    failure (a logging-table problem must not break sign-in mails).
    """
    if conn is None:
        return
    per_recipient = _env_int("A30_MAIL_RATE_PER_RECIPIENT_HOUR", 10)
    per_kind = _env_int("A30_MAIL_RATE_PER_KIND_HOUR", 5)
    if not per_recipient and not per_kind:
        return
    try:
        window_start = utc_after(hours=-1)
        if per_recipient:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM mail_deliveries WHERE recipient = ? AND status = 'sent' AND created_at > ?",
                (recipient, window_start),
            ).fetchone()
            if row and int(row["cnt"]) >= per_recipient:
                raise MailRateLimitedError(f"mail rate guard: {per_recipient}/hour per recipient reached")
        if per_kind:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM mail_deliveries WHERE recipient = ? AND kind = ? AND status = 'sent' AND created_at > ?",
                (recipient, kind, window_start),
            ).fetchone()
            if row and int(row["cnt"]) >= per_kind:
                raise MailRateLimitedError(f"mail rate guard: {per_kind}/hour per kind reached for {kind}")
    except MailRateLimitedError:
        raise
    except Exception:
        logger.warning("mail rate guard lookup failed; allowing send", exc_info=True)


def _send_with_channels(conn: Any, *, recipient: str, kind: str, build_message: Any, strict: bool, log_context: str) -> str:
    """Shared channel cascade for transactional mail: gmail API -> SMTP -> log.

    build_message(sender) -> EmailMessage renders for the channel's From address
    (A30_MAIL_FROM on the gmail path, SMTP_FROM_EMAIL on the smtp path).
    ``strict`` raises RuntimeError in staging/production when no channel works,
    for mails whose loss breaks a flow (login/register codes). Non-strict mails
    (welcome, digests) fall back to the log channel and never raise.
    """
    check_mail_rate_guard(conn, recipient=recipient, kind=kind)
    sender = os.getenv("A30_MAIL_FROM", "").strip()

    token = (_gmail_connection_token(conn) if conn is not None else None) or owner_gmail_token()
    if token:
        message = build_message(sender)
        if send_with_retry(lambda: _send_via_gmail_api(token, message)):
            return "gmail"
        logger.error("gmail send channel failed for %s", kind)
        # A stored access token can be rejected (401) while its expires_at still
        # looks valid (revoked/rotated). Force one refresh and retry once.
        fresh = None
        try:
            fresh = (_gmail_connection_token(conn, force_refresh=True) if conn is not None else None) or owner_gmail_token(force_refresh=True)
        except Exception:
            logger.exception("forced gmail token refresh failed")
        if fresh and fresh != token:
            if send_with_retry(lambda: _send_via_gmail_api(fresh, message)):
                return "gmail"
            logger.error("gmail send channel failed after forced refresh for %s", kind)

    try:
        from app.email import _required_config, is_email_configured

        if is_email_configured():
            host, port, smtp_from, username, password, use_ssl, starttls, _app_url = _required_config()
            import smtplib
            import ssl

            message = build_message(smtp_from)
            context = ssl.create_default_context()
            if use_ssl:
                with smtplib.SMTP_SSL(host, port, timeout=10, context=context) as smtp:
                    if username:
                        smtp.login(username, password)
                    smtp.send_message(message)
            else:
                with smtplib.SMTP(host, port, timeout=10) as smtp:
                    smtp.ehlo()
                    if starttls:
                        smtp.starttls(context=context)
                        smtp.ehlo()
                    if username:
                        smtp.login(username, password)
                    smtp.send_message(message)
            return "smtp"
    except Exception:
        logger.exception("smtp send channel failed for %s", kind)

    if strict and os.getenv("APP_ENV", "development").lower() in {"staging", "production"}:
        raise RuntimeError(f"No transactional mail channel available for {kind} delivery")
    # PII: log the recipient's domain only, never the local part (S27 scan + retro finding 1).
    mail_domain = recipient.rsplit("@", 1)[-1] if "@" in recipient else "unknown"
    logger.info("%s for ***@%s: %s (log channel, development only)", kind.upper(), mail_domain, log_context)
    return "log"


def deliver_login_code(conn: Any, *, recipient: str, display_name: str, code: str, purpose: str = "login") -> str:
    """Send the one-time login code. Returns the channel used: gmail | smtp | log.

    Raises nothing on the log channel; raises RuntimeError in production when no
    channel is configured so the caller can invalidate the code.
    """
    return _send_with_channels(
        conn,
        recipient=recipient,
        kind="login_code" if purpose != "register" else "register_code",
        build_message=lambda sender: _build_login_code_message(sender, recipient, display_name, code, purpose),
        strict=True,
        log_context=code,
    )


def public_app_url() -> str:
    """Absolute app origin used in mail links; empty string when unconfigured."""
    return os.getenv("PUBLIC_APP_URL", "").strip().rstrip("/")


def reset_delivery_configured() -> bool:
    """True when at least one channel can deliver a password-reset mail (G03).

    Either SMTP env config (off-Render / paid tiers) or the owner's Gmail
    connection (the primary path on Render's free tier).
    """
    try:
        from app.email import is_email_configured

        if is_email_configured():
            return True
    except Exception:
        pass
    try:
        return owner_gmail_token() is not None
    except Exception:
        return False


def deliver_password_reset(conn: Any, *, recipient: str, display_name: str, reset_url: str) -> str:
    """Send the password-reset link through the shared channel cascade (G03).

    Strict like the login code: in staging/production a missing channel raises
    so the caller can invalidate the token instead of leaving a dead link.
    """
    from app.services.mail_templates import render_template

    rendered = render_template("password_reset", display_name=display_name, reset_url=reset_url)
    return _send_with_channels(
        conn,
        recipient=recipient,
        kind="password_reset",
        build_message=lambda sender: build_plain_message(sender, recipient, rendered.subject, rendered.body),
        strict=True,
        log_context=reset_url,
    )


def deliver_welcome_email(conn: Any, *, recipient: str, display_name: str, tenant_name: str) -> str:
    """Send the post-registration welcome mail (G02, Arabic template).

    Never raises: a lost welcome mail must not fail or roll back registration.
    """
    from app.services.mail_templates import render_template

    rendered = render_template("welcome", display_name=display_name, tenant_name=tenant_name)
    return _send_with_channels(
        conn,
        recipient=recipient,
        kind="welcome",
        build_message=lambda sender: build_plain_message(sender, recipient, rendered.subject, rendered.body),
        strict=False,
        log_context="welcome mail body logged",
    )


def record_mail_delivery(conn: Any, *, recipient: str, kind: str, channel: str, status: str, error: str | None = None) -> None:
    """Owner-visible log of every transactional send attempt. Never raises."""
    from uuid import uuid4

    from app.observability import log_event

    try:
        conn.execute(
            "INSERT INTO mail_deliveries (id, recipient, kind, channel, status, error, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (str(uuid4()), recipient, kind, channel, status, (error or "")[:300] or None, utc_now()),
        )
    except Exception:
        log_event("mail.delivery_log_failed")


def deliver_welcome_task(email: str, display_name: str, tenant_name: str) -> None:
    """Background welcome mail (G02); logged in mail_deliveries, never raises."""
    from app.db import db_session

    try:
        with db_session() as conn:
            channel = deliver_welcome_email(conn, recipient=email, display_name=display_name, tenant_name=tenant_name)
            record_mail_delivery(conn, recipient=email, kind="welcome", channel=channel, status="sent")
    except Exception as exc:
        logger.exception("welcome mail delivery failed")
        with db_session() as conn:
            record_mail_delivery(conn, recipient=email, kind="welcome", channel="none", status="failed", error=str(exc))
