"""Auth & identity group: registration, sessions, email codes, Google sign-in, refresh, logout, password reset, /me.

Extracted from main.py (main.py split, slice 19). Handlers are private; register_auth()
attaches them to the app. main.py imports the cookie helpers from here for
register_sessions. Dependencies come from app.* modules, never from main (circular).
"""
from __future__ import annotations

import hmac
import json
import logging
import os
import re
import secrets
import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from fastapi import BackgroundTasks, Body, Depends, Query, Request, Response

from app.analytics import capture_event
from app.client_ip import client_ip as client_ip_of
from app.config import settings
from app.db import db_session
from app.deps import ApiError, get_current_context, verify_csrf_if_cookie_auth
from app.envelope import error_response, ok_response
from app.helpers import is_past, record_audit_event, utc_after, utc_now
from app.lockdown import email_allowed, lockdown_enabled
from app.observability import log_event, metrics
from app.rate_limit import auth_rate_limiter, login_email_limiter, password_reset_confirm_limiter, password_reset_request_limiter
from app.services.google_signin import (
    STATE_TTL_SECONDS as GOOGLE_STATE_TTL_SECONDS,
    build_authorization_url as build_google_authorization_url,
    exchange_code as exchange_google_code,
    google_signin_config,
    is_valid_challenge as is_valid_google_challenge,
    issue_state as issue_google_state,
    nonce_matches as google_nonce_matches,
    parse_state as parse_google_state,
    parse_state_full as parse_google_state_full,
    verify_id_token as verify_google_id_token,
    verify_state as verify_google_state,
)
from app.services.transactional_mail import deliver_login_code, deliver_password_reset, public_app_url, reset_delivery_configured
from app.tiers import set_access_tier
from contracts import (
    EmailCodeRequest,
    EmailCodeVerifyRequest,
    GoogleSignInCallbackRequest,
    GoogleTicketRequest,
    LogoutRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RefreshTokenRequest,
    RegisterCodeRequest,
    RegisterRequest,
    SessionCreateRequest,
)
from policies.password_policy import check_signup_password
from app.security import (
    create_access_token,
    decode_refresh_token,
    generate_csrf_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    needs_rehash,
    verify_password,
)
from app.services.transactional_mail import deliver_welcome_task as _deliver_welcome
from app.services.transactional_mail import record_mail_delivery as _record_mail_delivery
from domain import TenantContext

logger = logging.getLogger("a30.api")


def register_auth(app) -> None:
    app.post("/api/v1/auth/register/code", status_code=202, summary="Email a verification code for invite registration", tags=["Auth"])(_request_registration_code)
    app.post("/api/v1/auth/register", status_code=201, summary="Register user and workspace", tags=["Auth"])(_register_account)
    app.post("/api/v1/auth/session", summary="Login and create session", tags=["Auth"])(_create_session)
    app.post("/api/v1/auth/email-code/request", status_code=202, summary="Request a one-time email sign-in code", tags=["Auth"])(_request_email_code)
    app.post("/api/v1/auth/email-code/verify", summary="Sign in with a one-time email code", tags=["Auth"])(_verify_email_code)
    app.get("/api/v1/auth/google/callback", summary="Google redirect target: sign in or sign up, then hand off to the web app", tags=["Auth"], include_in_schema=True)(_google_signin_redirect)
    app.post("/api/v1/auth/google/exchange", summary="Trade the one-time Google hand-off ticket for a session", tags=["Auth"])(_google_signin_exchange)
    app.get("/api/v1/auth/google/start", summary="Start Sign in with Google", tags=["Auth"])(_google_signin_start)
    app.post("/api/v1/auth/google/callback", summary="Finish Sign in with Google", tags=["Auth"])(_google_signin_callback)
    app.post("/api/v1/auth/refresh", summary="Rotate refresh token", tags=["Auth"])(_refresh_session)
    app.post("/api/v1/auth/logout", summary="Revoke session and clear cookies", tags=["Auth"])(_logout_session)
    app.post("/api/v1/auth/password-reset/request", status_code=202, summary="Request a password reset link", tags=["Auth"])(_request_password_reset)
    app.post("/api/v1/auth/password-reset/confirm", summary="Set a new password using a reset token", tags=["Auth"])(_confirm_password_reset)
    app.get("/api/v1/me", summary="Current user profile and memberships", tags=["Auth"])(_get_me)


def _set_auth_cookies(response: Response, *, access_token: str, refresh_token: str, csrf_token: str) -> None:
    secure = settings.effective_cookie_secure
    samesite = settings.cookie_samesite
    response.set_cookie(
        key="ai_access_token",
        value=access_token,
        httponly=True,
        secure=secure,
        samesite=samesite,
        max_age=settings.access_token_ttl_seconds,
        path="/",
    )
    response.set_cookie(
        key="ai_refresh_token",
        value=refresh_token,
        httponly=True,
        secure=secure,
        samesite=samesite,
        max_age=settings.refresh_token_ttl_seconds,
        path="/api/v1/auth",
    )
    response.set_cookie(
        key="ai_csrf_token",
        value=csrf_token,
        httponly=False,
        secure=secure,
        samesite=samesite,
        max_age=settings.refresh_token_ttl_seconds,
        path="/",
    )


# Browser coordination only. This value grants nothing and never enters a token
# or an authentication decision. It is stable across rotations of one sign-in.
_BROWSER_SESSION_GENERATION = "a30_browser_session_generation"


def _set_browser_session_generation(response: Response, generation: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{32}", generation):
        return
    response.set_cookie(
        key=_BROWSER_SESSION_GENERATION,
        value=generation,
        httponly=False,
        secure=settings.effective_cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.refresh_token_ttl_seconds,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(key="ai_access_token", path="/")
    response.delete_cookie(key="ai_refresh_token", path="/api/v1/auth")
    response.delete_cookie(key="ai_csrf_token", path="/")
    response.delete_cookie(key=_BROWSER_SESSION_GENERATION, path="/")


def _registration_code_key(email: str) -> str:
    return "reg:" + email.strip().lower()


def _consume_registration_code(conn: Any, email: str, code: str | None) -> None:
    """Verify the emailed registration code (single use, 10 min, 5 attempts)."""
    if not code:
        raise ApiError(403, "EMAIL_VERIFICATION_REQUIRED", "Enter the verification code sent to your email")
    key = _registration_code_key(email)
    row = conn.execute(
        "SELECT * FROM email_login_codes WHERE email = ? AND consumed_at IS NULL ORDER BY created_at DESC LIMIT 1",
        (key,),
    ).fetchone()
    if not row or is_past(row["expires_at"]) or int(row["attempts"] or 0) >= 5:
        raise ApiError(403, "EMAIL_VERIFICATION_REQUIRED", "Verification code is invalid or expired")
    if not hmac.compare_digest(str(row["code_hash"]), hash_token(code)):
        with db_session() as count_conn:
            count_conn.execute("UPDATE email_login_codes SET attempts = attempts + 1 WHERE id = ?", (row["id"],))
        raise ApiError(403, "EMAIL_VERIFICATION_REQUIRED", "Verification code is invalid or expired")
    conn.execute("UPDATE email_login_codes SET consumed_at = ? WHERE id = ?", (utc_now(), row["id"]))


def _deliver_registration_code(email: str, code: str, code_id: str) -> None:
    try:
        with db_session() as conn:
            channel = deliver_login_code(conn, recipient=email, display_name="", code=code, purpose="register")
            _record_mail_delivery(conn, recipient=email, kind="register_code", channel=channel, status="sent")
    except Exception as exc:
        logger.exception("registration code delivery failed")
        with db_session() as conn:
            conn.execute("UPDATE email_login_codes SET consumed_at = ? WHERE id = ?", (utc_now(), code_id))
            _record_mail_delivery(conn, recipient=email, kind="register_code", channel="none", status="failed", error=str(exc))


def _request_registration_code(request: Request, background_tasks: BackgroundTasks, body: RegisterCodeRequest):
    email = body.email.strip().lower()
    client_ip = client_ip_of(request)
    generic = {"status": "accepted", "message": "If the invite and email are valid, a verification code will be sent."}
    ip_ok, _ = password_reset_request_limiter.allow(f"regip:{client_ip}", limit=10)
    em_ok, _ = password_reset_request_limiter.allow(f"regem:{hash_token(email)}", limit=5)
    if not ip_ok or not em_ok:
        return ok_response(request, generic, status_code=202)
    delivery = None
    with db_session() as conn:
        if email_allowed(email):
            valid = True  # open registration for this address: no invite needed
        else:
            invite_row = (
                conn.execute("SELECT * FROM invite_codes WHERE code_hash = ?", (hash_token(body.invite_code.strip()),)).fetchone()
                if body.invite_code
                else None
            )
            valid = bool(
                invite_row
                and not invite_row["revoked_at"]
                and int(invite_row["uses"] or 0) < int(invite_row["max_uses"] or 1)
                and not is_past(invite_row["expires_at"])
            )
        exists = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if valid and not exists and "@" in email:
            key = _registration_code_key(email)
            now = utc_now()
            conn.execute("UPDATE email_login_codes SET consumed_at = ? WHERE email = ? AND consumed_at IS NULL", (now, key))
            code = f"{secrets.randbelow(1000000):06d}"
            code_id = str(uuid4())
            expires_at = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat().replace("+00:00", "Z")
            conn.execute(
                "INSERT INTO email_login_codes (id, email, code_hash, attempts, expires_at, consumed_at, created_at) VALUES (?, ?, ?, 0, ?, NULL, ?)",
                (code_id, key, hash_token(code), expires_at, now),
            )
            delivery = (email, code, code_id)
    if delivery:
        background_tasks.add_task(_deliver_registration_code, *delivery)
    return ok_response(request, generic, status_code=202)





def _register_account(request: Request, background_tasks: BackgroundTasks, body: RegisterRequest):
    email = body.email.strip().lower()
    if check_signup_password(body.password, email=email):
        raise ApiError(422, "WEAK_PASSWORD", "Password is too common or contains your email address")
    now = utc_now()
    user_id = str(uuid4())
    tenant_id = str(uuid4())
    project_id = str(uuid4())
    invite_row = None
    with db_session() as conn:
        if not email_allowed(email):
            # Registration is closed unless the caller holds a valid invite code.
            if not body.invite_code:
                raise ApiError(403, "REGISTRATION_CLOSED", "Registration is temporarily closed")
            invite_row = conn.execute(
                "SELECT * FROM invite_codes WHERE code_hash = ?",
                (hash_token(body.invite_code.strip()),),
            ).fetchone()
            if (
                not invite_row
                or invite_row["revoked_at"]
                or int(invite_row["uses"] or 0) >= int(invite_row["max_uses"] or 1)
                or is_past(invite_row["expires_at"])
            ):
                raise ApiError(403, "REGISTRATION_CLOSED", "Registration is temporarily closed")
        # Every new sign-up must prove control of the email address.
        if invite_row or registration_code_required():
            _consume_registration_code(conn, email, body.email_code)
        if conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone():
            raise ApiError(409, "CONFLICT", "Email is already registered")
        if conn.execute("SELECT id FROM tenants WHERE slug = ?", (body.tenant_slug,)).fetchone():
            raise ApiError(409, "CONFLICT", "Tenant slug is already taken")

        conn.execute(
            "INSERT INTO tenants (id, slug, name, plan, status, created_at, updated_at) VALUES (?, ?, ?, 'standard', 'active', ?, ?)",
            (tenant_id, body.tenant_slug, body.tenant_name, now, now),
        )
        conn.execute(
            "INSERT INTO users (id, email, display_name, password_hash, mfa_enabled, status, invited, created_at, updated_at) VALUES (?, ?, ?, ?, ?, 'active', ?, ?, ?)",
            (
                user_id,
                email,
                body.display_name,
                hash_password(body.password),
                False if conn.dialect == "postgresql" else 0,
                (True if conn.dialect == "postgresql" else 1) if invite_row else (False if conn.dialect == "postgresql" else 0),
                now,
                now,
            ),
        )
        if invite_row:
            # Atomic guarded increment: two concurrent registrations with the same
            # code cannot both pass — the loser's rowcount is 0 and it rolls back
            # with the same closed-registration response.
            consumed = conn.execute(
                "UPDATE invite_codes SET uses = uses + 1 WHERE id = ? AND uses < max_uses AND revoked_at IS NULL",
                (invite_row["id"],),
            )
            if int(consumed.rowcount or 0) != 1:
                raise ApiError(403, "REGISTRATION_CLOSED", "Registration is temporarily closed")
        conn.set_tenant_context(tenant_id)
        conn.execute(
            "INSERT INTO tenant_memberships (id, tenant_id, user_id, role, status, created_at) VALUES (?, ?, ?, 'owner', 'active', ?)",
            (str(uuid4()), tenant_id, user_id, now),
        )
        # Provision a primary project atomically so a newly registered user
        # can create conversations and tasks immediately after signing in.
        conn.execute(
            """
            INSERT INTO projects
                (id, tenant_id, owner_id, key, name, description, status, created_at, updated_at)
            VALUES (?, ?, ?, 'main', ?, ?, 'active', ?, ?)
            """,
            (project_id, tenant_id, user_id, body.tenant_name, "Primary A30 workspace", now, now),
        )
        record_audit_event(
            conn,
            tenant_id=tenant_id,
            actor_type="user",
            actor_id=user_id,
            action="auth.registered",
            resource_type="user",
            resource_id=user_id,
            outcome="success",
        )
        if invite_row:
            # S17: accepting an invite sets the invite's tier (NULL reads as the lowest tier).
            set_access_tier(
                conn,
                tenant_id=tenant_id,
                actor_user_id=str(invite_row["created_by"] or user_id),
                target_user_id=user_id,
                new_tier=str(invite_row["access_tier"] or "chat_user"),
                source="invite_accept",
            )
        record_audit_event(
            conn,
            tenant_id=tenant_id,
            actor_type="user",
            actor_id=user_id,
            action="project.created",
            resource_type="project",
            resource_id=project_id,
            outcome="success",
            metadata={"source": "registration_bootstrap"},
        )
    background_tasks.add_task(_deliver_welcome, email, body.display_name, body.tenant_name)
    capture_event("user_registered", user_id, {"signup_method": "password"})
    return ok_response(
        request,
        {"user_id": user_id, "tenant_id": tenant_id, "tenant_slug": body.tenant_slug, "project_id": project_id, "role": "owner"},
        status_code=201,
    )


def _create_session(request: Request, body: SessionCreateRequest):
    email = body.email.strip().lower()
    email_ok, email_retry_after = login_email_limiter.allow(f"login-email:{email}")
    if not email_ok:
        metrics.inc("login_email_rate_limited_total")
        resp = error_response(request, status_code=429, code="RATE_LIMITED", message="Too many login attempts for this email")
        resp.headers["Retry-After"] = str(email_retry_after)
        return resp
    with db_session() as conn:
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not user or user["status"] != "active" or not verify_password(body.password, user["password_hash"]):
            raise ApiError(401, "UNAUTHENTICATED", "Invalid credentials")
        if not email_allowed(user["email"]) and not user["invited"]:
            raise ApiError(403, "ACCESS_LOCKED", "Access is temporarily restricted")

        if needs_rehash(user["password_hash"]):
            conn.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
                (hash_password(body.password), utc_now(), user["id"]),
            )

        return _issue_session(request, conn, dict(user), tenant_slug=body.tenant_slug, device_id=body.device_id, auth_method="password")







def _deliver_login_code(email: str, display_name: str, code: str, code_id: str) -> None:
    """Background delivery of a one-time login code; invalidates the code when no channel exists."""
    try:
        with db_session() as conn:
            channel = deliver_login_code(conn, recipient=email, display_name=display_name, code=code)
            _record_mail_delivery(conn, recipient=email, kind="login_code", channel=channel, status="sent")
    except Exception as exc:
        logger.exception("login code delivery failed")
        with db_session() as conn:
            conn.execute("UPDATE email_login_codes SET consumed_at = ? WHERE id = ?", (utc_now(), code_id))
            _record_mail_delivery(conn, recipient=email, kind="login_code", channel="none", status="failed", error=str(exc))
        metrics.inc("login_code_email_failures_total")


EMAIL_CODE_COOLDOWN_SECONDS = 60


def _email_code_in_cooldown(created_at: Any) -> bool:
    """True when a code created at `created_at` (datetime on PG, ISO text on SQLite) is under the cooldown."""
    if isinstance(created_at, datetime):
        dt = created_at
    else:
        try:
            dt = datetime.fromisoformat(str(created_at).strip().replace("Z", "+00:00"))
        except ValueError:
            return False
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - dt).total_seconds() < EMAIL_CODE_COOLDOWN_SECONDS


def _request_email_code(request: Request, background_tasks: BackgroundTasks, body: EmailCodeRequest):
    email = body.email.strip().lower()
    client_ip = client_ip_of(request)
    generic = {"status": "accepted", "message": "If the address is registered, a sign-in code will be sent."}

    ip_allowed, _ = password_reset_request_limiter.allow(f"ip:{client_ip}", limit=10)
    email_allowed_limit, _ = password_reset_request_limiter.allow(f"email:{hash_token(email)}", limit=5)
    if not ip_allowed or not email_allowed_limit:
        return ok_response(request, generic, status_code=202)

    delivery: tuple[str, str, str, str] | None = None
    with db_session() as conn:
        user = conn.execute("SELECT id, email, display_name, status FROM users WHERE email = ?", (email,)).fetchone()
        if user and user["status"] == "active" and (email_allowed(str(user["email"])) or user["invited"]):
            now = utc_now()
            # S02: per-address cooldown. A live code issued in the last
            # EMAIL_CODE_COOLDOWN_SECONDS stays valid; no new code or email is sent.
            recent = conn.execute(
                "SELECT created_at FROM email_login_codes WHERE email = ? AND consumed_at IS NULL ORDER BY created_at DESC LIMIT 1",
                (email,),
            ).fetchone()
            if recent and _email_code_in_cooldown(recent["created_at"]):
                return ok_response(request, generic, status_code=202)
            conn.execute("UPDATE email_login_codes SET consumed_at = ? WHERE email = ? AND consumed_at IS NULL", (now, email))
            code = f"{secrets.randbelow(1000000):06d}"
            code_id = str(uuid4())
            expires_at = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat().replace("+00:00", "Z")
            conn.execute(
                "INSERT INTO email_login_codes (id, email, code_hash, attempts, expires_at, consumed_at, created_at) VALUES (?, ?, ?, 0, ?, NULL, ?)",
                (code_id, email, hash_token(code), expires_at, now),
            )
            delivery = (email, str(user["display_name"]), code, code_id)

    if delivery:
        background_tasks.add_task(_deliver_login_code, *delivery)
    return ok_response(request, generic, status_code=202)


def _verify_email_code(request: Request, body: EmailCodeVerifyRequest):
    email = body.email.strip().lower()
    # Same per-IP throttle as password sign-in: the 5-attempts-per-code cap alone
    # lets an attacker retry unlimited times across many target addresses.
    client_ip = client_ip_of(request)
    ip_ok, retry_after = auth_rate_limiter.allow(f"auth:{client_ip}")
    if not ip_ok:
        raise ApiError(429, "RATE_LIMITED", f"Too many sign-in attempts. Retry after {retry_after} seconds.")
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM email_login_codes WHERE email = ? AND consumed_at IS NULL ORDER BY created_at DESC LIMIT 1",
            (email,),
        ).fetchone()
        now = utc_now()
        if not row or is_past(row["expires_at"]):
            raise ApiError(401, "UNAUTHENTICATED", "Invalid or expired code")
        if int(row["attempts"] or 0) >= 5:
            raise ApiError(401, "UNAUTHENTICATED", "Invalid or expired code")
        if not hmac.compare_digest(str(row["code_hash"]), hash_token(body.code)):
            # The failed attempt must persist even though this request raises,
            # and db_session rolls back on exception - so count it separately.
            with db_session() as count_conn:
                count_conn.execute("UPDATE email_login_codes SET attempts = attempts + 1 WHERE id = ?", (row["id"],))
            raise ApiError(401, "UNAUTHENTICATED", "Invalid or expired code")
        conn.execute("UPDATE email_login_codes SET consumed_at = ? WHERE id = ?", (now, row["id"]))

        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not user or user["status"] != "active":
            raise ApiError(401, "UNAUTHENTICATED", "Invalid or expired code")
        if not email_allowed(user["email"]) and not user["invited"]:
            raise ApiError(403, "ACCESS_LOCKED", "Access is temporarily restricted")
        return _issue_session(request, conn, dict(user), tenant_slug=None, device_id=body.device_id, auth_method="email_code")


def registration_code_required() -> bool:
    """Email-code verification for every sign-up. On by default in production/staging;
    off in development unless A30_REQUIRE_REGISTRATION_CODE=true (keeps local test fixtures simple)."""
    raw = os.getenv("A30_REQUIRE_REGISTRATION_CODE")
    if raw is not None:
        return raw.strip().lower() in {"1", "true", "yes"}
    return os.getenv("APP_ENV", "development").lower() in {"production", "staging"}


def _web_url() -> str:
    return os.getenv("A30_WEB_URL", "http://localhost:5173").strip().rstrip("/")


def _google_ticket_key(ticket: str) -> str:
    return "gt:" + hash_token(ticket)


def _provision_google_account(conn: Any, *, email: str, name: str, sub: str) -> dict[str, Any]:
    """Create user + own tenant + primary project for a verified Google identity."""
    now = utc_now()
    user_id, tenant_id, project_id = str(uuid4()), str(uuid4()), str(uuid4())
    local = re.sub(r"[^a-z0-9]+", "-", email.split("@")[0].lower()).strip("-") or "user"
    slug = f"{local[:40]}-{uuid4().hex[:6]}"
    display = (name or email.split("@")[0]).strip()[:120] or "User"
    pg = conn.dialect == "postgresql"
    conn.execute(
        "INSERT INTO tenants (id, slug, name, plan, status, created_at, updated_at) VALUES (?, ?, ?, 'standard', 'active', ?, ?)",
        (tenant_id, slug, f"{display} workspace"[:120], now, now),
    )
    conn.execute(
        "INSERT INTO users (id, email, display_name, password_hash, mfa_enabled, status, invited, google_sub, created_at, updated_at) VALUES (?, ?, ?, ?, ?, 'active', ?, ?, ?, ?)",
        (user_id, email, display, hash_password(secrets.token_urlsafe(32)), False if pg else 0, False if pg else 0, sub, now, now),
    )
    conn.set_tenant_context(tenant_id)
    conn.execute(
        "INSERT INTO tenant_memberships (id, tenant_id, user_id, role, status, created_at) VALUES (?, ?, ?, 'owner', 'active', ?)",
        (str(uuid4()), tenant_id, user_id, now),
    )
    conn.execute(
        "INSERT INTO projects (id, tenant_id, owner_id, key, name, description, status, created_at, updated_at) VALUES (?, ?, ?, 'main', ?, ?, 'active', ?, ?)",
        (project_id, tenant_id, user_id, f"{display} workspace"[:120], "Primary A30 workspace", now, now),
    )
    record_audit_event(conn, tenant_id=tenant_id, actor_type="user", actor_id=user_id, action="auth.registered", resource_type="user", resource_id=user_id, outcome="success", metadata={"method": "google", "email_verified": True})
    return {"id": user_id, "email": email, "status": "active", "invited": 0, "token_version": 0, "google_sub": sub, "display_name": display}


def _google_signin_redirect(request: Request, code: str | None = None, state: str | None = None, error: str | None = None):
    from fastapi.responses import RedirectResponse

    from_app = False
    parsed_state = parse_google_state_full(state, settings.secret_key) if state else None
    if parsed_state:
        from_app = parsed_state[1]

    def back(**params: str) -> RedirectResponse:
        # The Android app registers this scheme; the one-time ticket is useless without the
        # nonce that only the app's WebView holds, so a hijacked link cannot sign anyone in.
        base = "a30app://auth/google" if from_app else f"{_web_url()}/"
        return RedirectResponse(f"{base}?{urllib.parse.urlencode(params)}", status_code=302)

    config = google_signin_config()
    if error or not config or not code or not state:
        return back(google_error="cancelled" if error else "not_configured")
    # Login-CSRF binding: the state carries the browser challenge; the ticket we mint below
    # can only be redeemed with the matching secret nonce, which never leaves that browser.
    state_cn = parse_google_state(state, settings.secret_key)
    if not is_valid_google_challenge(state_cn):
        return back(google_error="state")
    try:
        tokens = exchange_google_code(code=code, config=config)
        id_token = tokens.get("id_token") if isinstance(tokens, dict) else None
        identity = verify_google_id_token(id_token=id_token, client_id=config["client_id"]) if id_token else None
    except Exception:
        logger.exception("google sign-in exchange failed")
        return back(google_error="exchange")
    if not identity:
        return back(google_error="identity")
    email = str(identity["email"]).strip().lower()
    ticket = secrets.token_urlsafe(32)
    try:
        with db_session() as conn:
            user = conn.execute("SELECT * FROM users WHERE google_sub = ? OR email = ?", (identity["sub"], email)).fetchone()
            if user:
                if user["status"] != "active":
                    return back(google_error="closed")
                if not email_allowed(user["email"]) and not user["invited"]:
                    return back(google_error="locked")
                if not user["google_sub"]:
                    conn.execute("UPDATE users SET google_sub = ?, updated_at = ? WHERE id = ?", (identity["sub"], utc_now(), user["id"]))
                user_id = str(user["id"])
            else:
                if not email_allowed(email):
                    return back(google_error="closed")
                user_id = str(_provision_google_account(conn, email=email, name=str(identity.get("name") or ""), sub=str(identity["sub"]))["id"])
            conn.execute(
                "INSERT INTO email_login_codes (id, email, code_hash, attempts, expires_at, consumed_at, created_at) VALUES (?, ?, ?, 0, ?, NULL, ?)",
                (str(uuid4()), _google_ticket_key(ticket), f"{user_id}|{state_cn}", (datetime.now(timezone.utc) + timedelta(minutes=2)).isoformat().replace("+00:00", "Z"), utc_now()),
            )
    except Exception:
        logger.exception("google sign-in provisioning failed")
        return back(google_error="server")
    return back(gt=ticket)


def _google_signin_exchange(request: Request, body: GoogleTicketRequest):
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM email_login_codes WHERE email = ? AND consumed_at IS NULL ORDER BY created_at DESC LIMIT 1",
            (_google_ticket_key(body.ticket),),
        ).fetchone()
        if not row or is_past(row["expires_at"]):
            raise ApiError(401, "UNAUTHENTICATED", "Invalid or expired sign-in ticket")
        conn.execute("UPDATE email_login_codes SET consumed_at = ? WHERE id = ?", (utc_now(), row["id"]))
        stored_user_id, _, stored_cn = str(row["code_hash"]).partition("|")
        if not google_nonce_matches(body.nonce, stored_cn):
            # Return (not raise) so the burn above commits: a wrong or missing nonce cannot be retried.
            return error_response(request, status_code=401, code="UNAUTHENTICATED", message="Invalid or expired sign-in ticket")
        user = conn.execute("SELECT * FROM users WHERE id = ?", (stored_user_id,)).fetchone()
        if not user or user["status"] != "active":
            raise ApiError(401, "UNAUTHENTICATED", "Invalid or expired sign-in ticket")
        return _issue_session(request, conn, dict(user), tenant_slug=None, device_id=body.device_id, auth_method="google")


def _google_signin_start(request: Request, cn: str | None = None, app: int = 0):
    config = google_signin_config()
    if not config:
        raise ApiError(501, "GOOGLE_SIGNIN_NOT_CONFIGURED", "Sign in with Google is not configured yet")
    if not is_valid_google_challenge(cn):
        raise ApiError(400, "VALIDATION_ERROR", "cn must be the 64-character hex sha256 of a browser-held nonce")
    state = issue_google_state(settings.secret_key, cn, app=bool(app))
    return ok_response(
        request,
        {
            "authorization_url": build_google_authorization_url(client_id=config["client_id"], redirect_uri=config["redirect_uri"], state=state),
            "state": state,
            "expires_in": GOOGLE_STATE_TTL_SECONDS,
        },
    )


def _google_signin_callback(request: Request, body: GoogleSignInCallbackRequest):
    config = google_signin_config()
    if not config:
        raise ApiError(501, "GOOGLE_SIGNIN_NOT_CONFIGURED", "Sign in with Google is not configured yet")
    if not google_nonce_matches(body.nonce, parse_google_state(body.state, settings.secret_key)):
        raise ApiError(401, "UNAUTHENTICATED", "Invalid or expired Google sign-in state")
    try:
        tokens = exchange_google_code(code=body.code, config=config)
    except Exception:
        raise ApiError(401, "UNAUTHENTICATED", "Google sign-in code exchange failed")
    id_token = tokens.get("id_token") if isinstance(tokens, dict) else None
    if not id_token:
        raise ApiError(401, "UNAUTHENTICATED", "Google did not return an identity token")
    try:
        identity = verify_google_id_token(id_token=id_token, client_id=config["client_id"])
    except Exception:
        identity = None
    if not identity:
        raise ApiError(401, "UNAUTHENTICATED", "Google identity could not be verified")

    with db_session() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE google_sub = ? OR email = ?",
            (identity["sub"], identity["email"]),
        ).fetchone()
        if not user or user["status"] != "active":
            raise ApiError(403, "REGISTRATION_CLOSED", "No account exists for this Google identity yet")
        if not email_allowed(user["email"]) and not user["invited"]:
            raise ApiError(403, "ACCESS_LOCKED", "Access is temporarily restricted")
        if not user["google_sub"]:
            # Google verified ownership of this email, so the identity is safe to link.
            conn.execute(
                "UPDATE users SET google_sub = ?, updated_at = ? WHERE id = ?",
                (identity["sub"], utc_now(), user["id"]),
            )
        return _issue_session(request, conn, dict(user), tenant_slug=None, device_id=body.device_id, auth_method="google")


def _session_tier(conn: Any, user_id: str) -> str:
    """Current access_tier from the DB (S12). The DB is the source of truth; the token claim is informational."""
    row = conn.execute("SELECT access_tier FROM users WHERE id = ?", (user_id,)).fetchone()
    return str((row["access_tier"] if row else None) or "chat_user")


def _issue_session(
    request: Request,
    conn: Any,
    user: dict[str, Any],
    *,
    tenant_slug: str | None,
    device_id: str | None,
    auth_method: str,
):
    """Shared session issuance for every sign-in method (password, Google, email code)."""
    conn.set_user_context(str(user["id"]))

    if tenant_slug:
        membership = conn.execute(
            """
            SELECT tm.tenant_id, tm.role
            FROM tenant_memberships tm
            JOIN tenants t ON t.id = tm.tenant_id
            WHERE tm.user_id = ? AND t.slug = ? AND tm.status = 'active' AND t.status = 'active'
            """,
            (user["id"], tenant_slug),
        ).fetchone()
    else:
        membership = conn.execute(
            """
            SELECT tm.tenant_id, tm.role
            FROM tenant_memberships tm
            JOIN tenants t ON t.id = tm.tenant_id
            WHERE tm.user_id = ? AND tm.status = 'active' AND t.status = 'active'
            ORDER BY tm.created_at ASC LIMIT 1
            """,
            (user["id"],),
        ).fetchone()

    if not membership:
        raise ApiError(403, "POLICY_DENIED", "No active tenant membership found")

    tenant_id = str(membership["tenant_id"])
    user_id = str(user["id"])
    role = str(membership["role"])
    conn.set_tenant_context(tenant_id)

    access_token = create_access_token(
        {"sub": user_id, "tenant_id": tenant_id, "role": role, "ver": int(user["token_version"] or 0), "tier": _session_tier(conn, user_id)}
    )
    raw_refresh = generate_refresh_token(user_id=user_id, tenant_id=tenant_id, ttl_seconds=settings.refresh_token_ttl_seconds)
    csrf_token = generate_csrf_token()
    now = utc_now()
    refresh_exp = utc_after(hours=max(1, settings.refresh_token_ttl_seconds // 3600))
    conn.execute(
        """
        INSERT INTO refresh_tokens (id, tenant_id, user_id, token_hash, family_id, device_id, expires_at, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (str(uuid4()), tenant_id, user_id, hash_token(raw_refresh), str(uuid4()), device_id, refresh_exp, now),
    )
    record_audit_event(
        conn,
        tenant_id=tenant_id,
        actor_type="user",
        actor_id=user_id,
        action="auth.session.created",
        resource_type="session",
        resource_id=user_id,
        outcome="success",
    )

    resp = ok_response(
        request,
        {
            "access_token": access_token,
            "refresh_token": raw_refresh,
            "csrf_token": csrf_token,
            "token_type": "bearer",
            "expires_in": settings.access_token_ttl_seconds,
            "tenant_id": tenant_id,
            "user_id": user_id,
            "role": role,
        },
    )
    _set_auth_cookies(resp, access_token=access_token, refresh_token=raw_refresh, csrf_token=csrf_token)
    _set_browser_session_generation(resp, uuid4().hex)
    capture_event("user_logged_in", user_id, {"auth_method": auth_method})
    return resp


def _lock_refresh_token_family(conn, token_digest: str, tenant_id: str, user_id: str) -> str | None:
    """Serialize all refresh/logout operations for a token family across API workers.

    The initial lookup is deliberately unlocked: every operation then takes the
    same transaction-scoped advisory lock before locking an individual token row.
    This prevents stale-token replay or logout from missing a concurrently-created
    descendant because of PostgreSQL READ COMMITTED statement snapshots.
    """
    family = conn.execute(
        "SELECT family_id FROM refresh_tokens WHERE token_hash = ? AND tenant_id = ? AND user_id = ?",
        (token_digest, tenant_id, user_id),
    ).fetchone()
    if not family:
        return None

    family_id = str(family["family_id"])
    if conn.dialect == "postgresql":
        conn.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(?, 0))",
            (family_id,),
        )
    return family_id


def _refresh_session(request: Request, body: RefreshTokenRequest | None = Body(default=None)):
    cookie_refresh = request.cookies.get("ai_refresh_token")
    used_cookie = cookie_refresh is not None and (body is None or not body.refresh_token)
    verify_csrf_if_cookie_auth(request, used_cookie)

    raw_refresh = (body.refresh_token if body and body.refresh_token else None) or cookie_refresh
    if not raw_refresh:
        raise ApiError(401, "UNAUTHENTICATED", "Missing refresh token")

    # Verify the signed tenant claim first. The tenant context must be set before
    # querying refresh_tokens because that table is protected by FORCE RLS.
    claims = decode_refresh_token(raw_refresh)
    if not claims:
        raise ApiError(401, "UNAUTHENTICATED", "Invalid or expired refresh token")
    tenant_id = str(claims["tenant_id"])
    user_id = str(claims["sub"])
    token_digest = hash_token(raw_refresh)

    with db_session(tenant_id=tenant_id) as conn:
        # Lock the family before any token row. Locking only the supplied row is
        # insufficient: replay/logout on an older token can race a rotation on
        # its descendant and miss that newly inserted row under READ COMMITTED.
        family_id = _lock_refresh_token_family(conn, token_digest, tenant_id, user_id)
        if family_id is None:
            raise ApiError(401, "UNAUTHENTICATED", "Invalid refresh token")

        refresh_query = "SELECT * FROM refresh_tokens WHERE token_hash = ?"
        if conn.dialect == "postgresql":
            refresh_query += " FOR UPDATE"
        row = conn.execute(refresh_query, (token_digest,)).fetchone()
        if (
            not row
            or str(row["tenant_id"]) != tenant_id
            or str(row["user_id"]) != user_id
            or str(row["family_id"]) != family_id
        ):
            raise ApiError(401, "UNAUTHENTICATED", "Invalid refresh token")

        if row["revoked_at"] is not None:
            conn.execute(
                "UPDATE refresh_tokens SET revoked_at = ? WHERE family_id = ? AND revoked_at IS NULL",
                (utc_now(), row["family_id"]),
            )
            record_audit_event(
                conn,
                tenant_id=tenant_id,
                actor_type="user",
                actor_id=user_id,
                action="auth.refresh_reuse_detected",
                resource_type="session",
                resource_id=str(row["family_id"]),
                outcome="denied",
            )
            conn.commit()
            raise ApiError(401, "UNAUTHENTICATED", "Refresh token reuse detected; session family revoked")

        expires_at = row["expires_at"]
        if isinstance(expires_at, datetime):
            expiry = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
        else:
            expiry = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=timezone.utc)
        if expiry <= datetime.now(timezone.utc):
            raise ApiError(401, "UNAUTHENTICATED", "Refresh token expired")

        membership = conn.execute(
            """
            SELECT tm.role, u.status AS user_status, t.status AS tenant_status, u.token_version AS token_version, u.access_tier AS access_tier
            FROM tenant_memberships tm
            JOIN users u ON u.id = tm.user_id
            JOIN tenants t ON t.id = tm.tenant_id
            WHERE tm.tenant_id = ? AND tm.user_id = ? AND tm.status = 'active'
            """,
            (tenant_id, user_id),
        ).fetchone()
        if not membership or membership["user_status"] != "active" or membership["tenant_status"] != "active":
            raise ApiError(403, "POLICY_DENIED", "Active tenant membership required")

        role = str(membership["role"])
        new_id = str(uuid4())
        new_raw_refresh = generate_refresh_token(
            user_id=user_id,
            tenant_id=tenant_id,
            ttl_seconds=settings.refresh_token_ttl_seconds,
        )
        # The access token must carry the CURRENT token_version: without "ver"
        # the claim defaults to 0 and every refreshed session dies with 401 as
        # soon as a password reset bumps token_version.
        new_access = create_access_token(
            {
                "sub": user_id,
                "tenant_id": tenant_id,
                "role": role,
                "ver": int(membership["token_version"] or 0),
                "tier": str(membership["access_tier"] or "chat_user"),
            }
        )
        new_csrf = generate_csrf_token()
        refresh_exp = utc_after(hours=max(1, settings.refresh_token_ttl_seconds // 3600))

        conn.execute(
            """
            INSERT INTO refresh_tokens (id, tenant_id, user_id, token_hash, family_id, device_id, expires_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (new_id, tenant_id, user_id, hash_token(new_raw_refresh), row["family_id"], row["device_id"], refresh_exp, utc_now()),
        )
        conn.execute(
            "UPDATE refresh_tokens SET revoked_at = ?, replaced_by_id = ? WHERE id = ?",
            (utc_now(), new_id, row["id"]),
        )
        record_audit_event(
            conn,
            tenant_id=tenant_id,
            actor_type="user",
            actor_id=user_id,
            action="auth.session.refreshed",
            resource_type="session",
            resource_id=new_id,
            outcome="success",
        )

    resp = ok_response(
        request,
        {
            "access_token": new_access,
            "refresh_token": new_raw_refresh,
            "csrf_token": new_csrf,
            "token_type": "bearer",
            "expires_in": settings.access_token_ttl_seconds,
            "tenant_id": tenant_id,
            "user_id": user_id,
            "role": role,
        },
    )
    _set_auth_cookies(resp, access_token=new_access, refresh_token=new_raw_refresh, csrf_token=new_csrf)
    if used_cookie:
        _set_browser_session_generation(resp, request.cookies.get(_BROWSER_SESSION_GENERATION, ""))
    return resp


def _logout_session(request: Request, body: LogoutRequest | None = Body(default=None)):
    cookie_refresh = request.cookies.get("ai_refresh_token")
    used_cookie = bool(request.cookies.get("ai_access_token") or cookie_refresh) and (body is None or not body.refresh_token)
    verify_csrf_if_cookie_auth(request, used_cookie)

    raw_refresh = (body.refresh_token if body and body.refresh_token else None) or cookie_refresh
    claims = decode_refresh_token(raw_refresh) if raw_refresh else None
    if claims:
        tenant_id = str(claims["tenant_id"])
        user_id = str(claims["sub"])
        token_digest = hash_token(raw_refresh)
        with db_session(tenant_id=tenant_id) as conn:
            family_id = _lock_refresh_token_family(conn, token_digest, tenant_id, user_id)
            if family_id is not None:
                logout_query = "SELECT tenant_id, user_id, family_id FROM refresh_tokens WHERE token_hash = ?"
                if conn.dialect == "postgresql":
                    logout_query += " FOR UPDATE"
                row = conn.execute(logout_query, (token_digest,)).fetchone()
            else:
                row = None
            if (
                row
                and str(row["tenant_id"]) == tenant_id
                and str(row["user_id"]) == user_id
                and str(row["family_id"]) == family_id
            ):
                now = utc_now()
                conn.execute(
                    "UPDATE refresh_tokens SET revoked_at = ? WHERE family_id = ? AND revoked_at IS NULL",
                    (now, row["family_id"]),
                )
                record_audit_event(
                    conn,
                    tenant_id=tenant_id,
                    actor_type="user",
                    actor_id=user_id,
                    action="auth.logout",
                    resource_type="session",
                    resource_id=str(row["family_id"]),
                    outcome="success",
                )

    resp = ok_response(request, {"status": "logged_out"})
    _clear_auth_cookies(resp)
    return resp


def _deliver_password_reset_email(user_id: str, recipient: str, display_name: str, raw_token: str, token_digest: str) -> None:
    """Send the reset link after the generic response; invalidate the token if delivery fails.

    G03: delivery goes through the shared transactional cascade (owner Gmail
    connection first, SMTP fallback) instead of SMTP only.
    """
    try:
        app_url = public_app_url()
        if not app_url:
            raise RuntimeError("PUBLIC_APP_URL is not configured")
        with db_session() as conn:
            channel = deliver_password_reset(
                conn,
                recipient=recipient,
                display_name=display_name,
                reset_url=f"{app_url}/#reset?token={raw_token}",
            )
            _record_mail_delivery(conn, recipient=recipient, kind="password_reset", channel=channel, status="sent")
    except Exception as exc:
        try:
            with db_session() as conn:
                conn.set_user_context(user_id)
                conn.execute(
                    "UPDATE password_reset_tokens SET used_at = ? WHERE token_hash = ? AND used_at IS NULL",
                    (utc_now(), token_digest),
                )
                _record_mail_delivery(conn, recipient=recipient, kind="password_reset", channel="none", status="failed", error=str(exc))
        except Exception as cleanup_exc:  # noqa: BLE001 - the 503 below still goes out; log that the dead reset token was not invalidated
            log_event("auth.password_reset_cleanup_failed", error_type=type(cleanup_exc).__name__)
        metrics.inc("password_reset_email_failures_total")


def _request_password_reset(
    request: Request,
    background_tasks: BackgroundTasks,
    body: PasswordResetRequest,
):
    email = body.email.strip().lower()
    client_ip = client_ip_of(request)
    generic = {"status": "accepted", "message": "If the address is registered, a password reset link will be sent."}

    # Keep abuse controls independent of account existence. Email-key throttling is
    # deliberately silent so it cannot become an account-enumeration oracle.
    ip_allowed, _ = password_reset_request_limiter.allow(f"ip:{client_ip}", limit=10)
    email_allowed, _ = password_reset_request_limiter.allow(f"email:{hash_token(email)}", limit=5)
    if not ip_allowed or not email_allowed:
        return ok_response(request, generic, status_code=202)

    if not reset_delivery_configured():
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Password reset email delivery is not configured")

    delivery: tuple[str, str, str, str, str] | None = None
    with db_session() as conn:
        user = conn.execute(
            "SELECT id, email, display_name, status FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        if user and user["status"] == "active":
            user_id = str(user["id"])
            conn.set_user_context(user_id)
            now = utc_now()
            conn.execute(
                "UPDATE password_reset_tokens SET used_at = ? WHERE user_id = ? AND used_at IS NULL",
                (now, user_id),
            )
            raw_token = secrets.token_urlsafe(32)
            token_digest = hash_token(raw_token)
            expires_at = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat().replace("+00:00", "Z")
            conn.execute(
                """
                INSERT INTO password_reset_tokens (id, user_id, token_hash, expires_at, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (str(uuid4()), user_id, token_digest, expires_at, now),
            )
            delivery = (user_id, str(user["email"]), str(user["display_name"]), raw_token, token_digest)

    if delivery:
        background_tasks.add_task(_deliver_password_reset_email, *delivery)
    return ok_response(request, generic, status_code=202)


def _confirm_password_reset(request: Request, body: PasswordResetConfirmRequest):
    if body.password != body.password_confirmation:
        raise ApiError(422, "VALIDATION_ERROR", "Password confirmation does not match")

    client_ip = client_ip_of(request)
    allowed, retry_after = password_reset_confirm_limiter.allow(f"ip:{client_ip}", limit=10)
    if not allowed:
        raise ApiError(429, "RATE_LIMITED", f"Too many reset attempts. Retry after {retry_after} seconds.")

    token_digest = hash_token(body.token)
    now = utc_now()
    with db_session() as conn:
        query = "SELECT id, user_id FROM password_reset_tokens WHERE token_hash = ? AND used_at IS NULL AND expires_at > ?"
        if conn.dialect == "postgresql":
            query += " FOR UPDATE"
        token_row = conn.execute(query, (token_digest, now)).fetchone()
        if not token_row:
            raise ApiError(400, "INVALID_RESET_TOKEN", "The reset link is invalid, expired, or already used")

        user_id = str(token_row["user_id"])
        conn.set_user_context(user_id)
        user = conn.execute("SELECT id, status, email FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user or user["status"] != "active":
            raise ApiError(400, "INVALID_RESET_TOKEN", "The reset link is invalid, expired, or already used")
        if check_signup_password(body.password, email=str(user["email"] or "")):
            raise ApiError(422, "WEAK_PASSWORD", "Password is too common or contains your email address")

        consumed = conn.execute(
            "UPDATE password_reset_tokens SET used_at = ? WHERE id = ? AND used_at IS NULL AND expires_at > ?",
            (now, token_row["id"], now),
        )
        if consumed.rowcount != 1:
            raise ApiError(400, "INVALID_RESET_TOKEN", "The reset link is invalid, expired, or already used")

        conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ?, token_version = token_version + 1 WHERE id = ?",
            (hash_password(body.password), now, user_id),
        )
        memberships = conn.execute(
            "SELECT tenant_id FROM tenant_memberships WHERE user_id = ? AND status = 'active'",
            (user_id,),
        ).fetchall()
        for membership in memberships:
            tenant_id = str(membership["tenant_id"])
            conn.set_tenant_context(tenant_id)
            conn.execute(
                "UPDATE refresh_tokens SET revoked_at = ? WHERE tenant_id = ? AND user_id = ? AND revoked_at IS NULL",
                (now, tenant_id, user_id),
            )
            record_audit_event(
                conn,
                tenant_id=tenant_id,
                actor_type="user",
                actor_id=user_id,
                action="auth.password_reset",
                resource_type="user",
                resource_id=user_id,
                outcome="success",
            )

        conn.execute(
            "UPDATE password_reset_tokens SET used_at = ? WHERE user_id = ? AND used_at IS NULL",
            (now, user_id),
        )

    capture_event("user_password_reset", user_id, {"session_revocation": "refresh_tokens"})
    response = ok_response(request, {"status": "password_updated", "message": "Password updated. Please sign in again."})
    _clear_auth_cookies(response)
    return response


def _get_me(request: Request, ctx: TenantContext = Depends(get_current_context)):
    with db_session() as conn:
        conn.set_user_context(ctx.user_id)
        user = conn.execute(
            "SELECT id, email, display_name, mfa_enabled, status, created_at, access_tier FROM users WHERE id = ?",
            (ctx.user_id,),
        ).fetchone()
        memberships = conn.execute(
            """
            SELECT tm.tenant_id, t.slug, t.name, tm.role, tm.status
            FROM tenant_memberships tm
            JOIN tenants t ON t.id = tm.tenant_id
            WHERE tm.user_id = ?
            """,
            (ctx.user_id,),
        ).fetchall()
    return ok_response(
        request,
        {
            "user": dict(user) if user else None,
            "access_tier": ctx.access_tier,
            "active_tenant_id": ctx.tenant_id,
            "memberships": [dict(m) for m in memberships],
        },
    )

