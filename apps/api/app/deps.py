from __future__ import annotations

import hmac
import os
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.db import db_session
from app.envelope import sanitize_request_id
from app.lockdown import allowed_emails, email_allowed
from app.security import decode_access_token
from domain import Role, TenantContext
from policies import has_permission

bearer_scheme = HTTPBearer(auto_error=False)
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(message)


def verify_csrf_if_cookie_auth(request: Request, used_cookie: bool) -> None:
    if not used_cookie or request.method.upper() in SAFE_METHODS:
        return
    csrf_cookie = request.cookies.get("ai_csrf_token")
    csrf_header = request.headers.get("X-CSRF-Token")
    if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
        raise ApiError(403, "CSRF_FAILED", "Missing or invalid CSRF token")


def get_current_context(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    x_correlation_id: str | None = Header(default=None),
    x_trace_id: str | None = Header(default=None),
) -> TenantContext:
    token: str | None = None
    used_cookie = False

    if credentials is not None and credentials.credentials:
        token = credentials.credentials
    elif request.cookies.get("ai_access_token"):
        token = request.cookies.get("ai_access_token")
        used_cookie = True

    if not token:
        raise ApiError(401, "UNAUTHENTICATED", "Missing authentication token")

    verify_csrf_if_cookie_auth(request, used_cookie)

    claims = decode_access_token(token)
    if not claims:
        raise ApiError(401, "UNAUTHENTICATED", "Invalid or expired token")

    user_id = claims.get("sub")
    tenant_id = claims.get("tenant_id")
    if not user_id or not tenant_id:
        raise ApiError(401, "UNAUTHENTICATED", "Malformed token claims")

    with db_session() as conn:
        # Membership discovery is allowed only for the authenticated user under FORCE RLS.
        conn.set_user_context(str(user_id))
        row = conn.execute(
            """
            SELECT tm.role, u.status AS user_status, u.token_version AS token_version, t.status AS tenant_status, u.email AS user_email, u.invited AS user_invited, u.access_tier AS access_tier
            FROM tenant_memberships tm
            JOIN users u ON u.id = tm.user_id
            JOIN tenants t ON t.id = tm.tenant_id
            WHERE tm.tenant_id = ? AND tm.user_id = ? AND tm.status = 'active'
            """,
            (tenant_id, user_id),
        ).fetchone()

    if not row or row["user_status"] != "active" or row["tenant_status"] != "active":
        raise ApiError(403, "POLICY_DENIED", "Active tenant membership required")
    if not email_allowed(str(row["user_email"])) and not row["user_invited"]:
        raise ApiError(403, "ACCESS_LOCKED", "Access is temporarily restricted")
    if int(claims.get("ver", 0)) != int(row["token_version"] or 0):
        raise ApiError(401, "UNAUTHENTICATED", "Session has been revoked")

    correlation_id = sanitize_request_id(x_correlation_id) or getattr(request.state, "request_id", str(uuid4()))
    trace_id = sanitize_request_id(x_trace_id) or str(uuid4())
    return TenantContext(
        tenant_id=str(tenant_id),
        user_id=str(user_id),
        role=Role(row["role"]),
        correlation_id=correlation_id,
        trace_id=trace_id,
        access_tier=str(row["access_tier"] or "chat_user"),
    )



def prometheus_public() -> bool:
    """N2: /api/v1/metrics/prometheus requires a session with usage:read by default (closed since
    2026-12-06); set A30_PROMETHEUS_PUBLIC=1 only for an internal scraper with no public route to it.
    Read at request time so a deploy-time env change takes effect without code changes."""
    return os.getenv("A30_PROMETHEUS_PUBLIC", "0").strip().lower() in {"1", "true", "on", "yes"}


def enforce_prometheus_access(request: Request) -> None:
    """Gate for the Prometheus exposition route unless A30_PROMETHEUS_PUBLIC=1.

    Reuses get_current_context so token revocation, membership status and the owner
    allowlist behave exactly as on every other authenticated route."""
    if prometheus_public():
        return
    auth = request.headers.get("Authorization", "")
    credentials = (
        HTTPAuthorizationCredentials(scheme="Bearer", credentials=auth[7:].strip())
        if auth.lower().startswith("bearer ")
        else None
    )
    ctx = get_current_context(request, credentials, None, None)
    if not has_permission(ctx.role, "usage:read"):
        raise ApiError(403, "POLICY_DENIED", "Missing required permission: usage:read")

def require_perm(permission: str):
    def _checker(ctx: TenantContext = Depends(get_current_context)) -> TenantContext:
        if not has_permission(ctx.role, permission):
            raise ApiError(403, "POLICY_DENIED", f"Missing required permission: {permission}")
        return ctx

    return _checker


_TIER_RANK = {"chat_user": 0, "subscriber": 1, "super_admin": 2}


def require_tier(minimum: str):
    """S13: dependency that requires at least the given access tier.

    Effective tier = the DB access_tier, except that an account on the platform
    owner allowlist counts as super_admin. ADR-0002 backfill is undecided, so an
    owner whose users.access_tier was never promoted must not be locked out of
    a route that works for them today. Denial uses the existing owner-only
    403 envelope (POLICY_DENIED, "Owner account only").
    """
    if minimum not in _TIER_RANK:
        raise ValueError(f"unknown access tier: {minimum}")

    def _checker(ctx: TenantContext = Depends(get_current_context)) -> TenantContext:
        tier = ctx.access_tier if ctx.access_tier in _TIER_RANK else "chat_user"
        if _TIER_RANK[tier] < _TIER_RANK[minimum]:
            with db_session() as conn:
                conn.set_user_context(ctx.user_id)
                me = conn.execute("SELECT email FROM users WHERE id = ?", (ctx.user_id,)).fetchone()
            if me and str(me["email"]).strip().lower() in allowed_emails():
                tier = "super_admin"
        if _TIER_RANK[tier] < _TIER_RANK[minimum]:
            raise ApiError(403, "POLICY_DENIED", "Owner account only")
        return ctx

    return _checker


@dataclass(frozen=True)
class OwnScope:
    """S14: the caller's own-data scope. Use it to filter subscriber-owned rows by user_id."""

    user_id: str
    tenant_id: str

    def where(self, column: str = "user_id") -> tuple[str, tuple[str, ...]]:
        """SQL fragment (starts with ' AND ') and params restricting rows to the caller."""
        if not column.replace("_", "").replace(".", "").isalnum():
            raise ValueError("unsafe column name")
        return f" AND {column} = ?", (self.user_id,)


def require_subscriber_scope(ctx: TenantContext = Depends(get_current_context)) -> OwnScope:
    """S14: subscriber tier or higher, returning an OwnScope so queries stay own-data only.

    Deliberately NOT wired onto contacts or notifications preference routes: every
    account is chat_user until the ADR-0002 backfill is decided, so enforcing it
    would 403 all current users. The op allows wiring only where behavior does not
    change; no route qualifies yet. Pinned by test_contacts_and_notifications_stay_unwired_for_now.
    """
    if _TIER_RANK.get(ctx.access_tier, 0) < _TIER_RANK["subscriber"]:
        raise ApiError(403, "POLICY_DENIED", "Subscriber access required")
    return OwnScope(user_id=ctx.user_id, tenant_id=ctx.tenant_id)


CHAT_USER_AREAS = frozenset({"chat", "memory_own"})


def require_chat_user_scope(area: str):
    """S15: a chat_user may use only the chat and own-memory areas; higher tiers are not limited here.

    Wired (behavior-neutral) onto every Conversations-tagged route as area "chat" and
    every Memory-tagged route as area "memory_own": chat_user is allowed in both areas
    and higher tiers pass unrestricted, so no current request changes outcome. Wider
    enforcement (denying chat_user other areas) waits for the ADR-0002 backfill.
    """

    def _checker(ctx: TenantContext = Depends(get_current_context)) -> TenantContext:
        if ctx.access_tier == "chat_user" and area not in CHAT_USER_AREAS:
            raise ApiError(403, "POLICY_DENIED", "Not available for this access tier")
        return ctx

    return _checker
