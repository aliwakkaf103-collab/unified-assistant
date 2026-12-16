"""Integrations group: tool-connection CRUD and OAuth 2.0 + PKCE connect/callback/revoke.

Extracted from main.py (main.py split, slice 16). Handlers are private;
register_integrations() attaches them to the app. Dependencies come from app.* and
providers modules, never from main (circular import).
"""
from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from fastapi import Depends, Request

from app.config import settings
from app.db import db_session
from app.deps import ApiError, require_perm
from app.envelope import ok_response
from app.helpers import is_past, record_audit_event, require_uuid, utc_after, utc_now
from app.observability import log_event
from app.security import hash_token
from app.services.crypto_vault import decrypt_secret, encrypt_secret
from contracts import IntegrationCreateRequest, OAuthCallbackRequest, OAuthConnectRequest
from domain import TenantContext
from providers.oauth import OAUTH_PROVIDERS, OAuthTokenError, generate_pkce_pair, get_oauth_adapter


def register_integrations(app) -> None:
    app.get("/api/v1/integrations", summary="List integrations", tags=["Integrations"])(_list_integrations)
    app.post("/api/v1/integrations", status_code=201, summary="Connect integration", tags=["Integrations"])(_create_integration)
    app.delete("/api/v1/integrations/{integration_id}", summary="Revoke integration", tags=["Integrations"])(_revoke_integration)
    app.get("/api/v1/integrations/providers", summary="List supported OAuth 2.0 providers and allowed scopes", tags=["Integrations"])(_list_oauth_providers)
    app.post("/api/v1/integrations/connect", summary="Start OAuth 2.0 + PKCE authorization flow", tags=["Integrations"])(_start_oauth_connect)
    app.get("/api/v1/integrations/google/callback", summary="Browser landing endpoint for the Google OAuth consent redirect", tags=["Integrations"])(_google_oauth_browser_callback)
    app.post("/api/v1/integrations/callback", summary="Complete OAuth 2.0 callback and store encrypted tokens", tags=["Integrations"])(_finish_oauth_callback)
    app.post("/api/v1/integrations/{integration_id}/revoke", summary="Revoke OAuth tokens and disconnect integration", tags=["Integrations"])(_revoke_oauth_integration)


def _scopes_param(value: Any) -> str:
    """JSONB scopes come back from PG as a list but must be written as JSON text.

    SQLite returns the stored JSON text; PG (psycopg) returns a parsed list, and
    passing that list straight into an INSERT fails with 'invalid input syntax
    for type json' (this broke the live Google consent callback).
    """
    return value if isinstance(value, str) else json.dumps(value)


def _list_integrations(request: Request, ctx: TenantContext = Depends(require_perm("integration:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT id, tenant_id, project_id, provider, name, scopes, status, created_at, updated_at FROM tool_connections WHERE tenant_id = ? AND status != 'revoked'",
                (ctx.tenant_id,),
            ).fetchall()
        ]
    return ok_response(request, {"items": rows, "next_cursor": None})


def _create_integration(request: Request, body: IntegrationCreateRequest, ctx: TenantContext = Depends(require_perm("integration:write"))):
    conn_id = str(uuid4())
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        if body.project_id:
            project_id = require_uuid(body.project_id, "project_id")
            if not conn.execute("SELECT 1 FROM projects WHERE id = ? AND tenant_id = ?", (project_id, ctx.tenant_id)).fetchone():
                raise ApiError(404, "NOT_FOUND", "Project not found")
        conn.execute(
            """
            INSERT INTO tool_connections (id, tenant_id, project_id, provider, name, credential_ref, scopes, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)
            """,
            (conn_id, ctx.tenant_id, body.project_id, body.provider, body.name, body.credential_ref, json.dumps(body.scopes), now, now),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="integration.created",
            resource_type="tool_connection",
            resource_id=conn_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": conn_id, "provider": body.provider, "name": body.name, "status": "active"}, status_code=201)


def _revoke_integration(request: Request, integration_id: str, ctx: TenantContext = Depends(require_perm("integration:write"))):
    integration_id = require_uuid(integration_id, "integration_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT id FROM tool_connections WHERE id = ? AND tenant_id = ?", (integration_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Integration not found")
        now = utc_now()
        conn.execute("UPDATE tool_connections SET status = 'revoked', updated_at = ? WHERE id = ? AND tenant_id = ?", (now, integration_id, ctx.tenant_id))
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="integration.revoked",
            resource_type="tool_connection",
            resource_id=integration_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": integration_id, "status": "revoked"})


def _list_oauth_providers(request: Request, ctx: TenantContext = Depends(require_perm("integration:read"))):
    items = [
        {"provider": cfg.provider, "display_name": cfg.display_name, "allowed_scopes": sorted(cfg.allowed_scopes)}
        for cfg in OAUTH_PROVIDERS.values()
    ]
    return ok_response(request, {"items": items})


def _start_oauth_connect(
    request: Request,
    body: OAuthConnectRequest,
    ctx: TenantContext = Depends(require_perm("integration:write")),
):
    import os
    import secrets

    adapter = get_oauth_adapter(body.provider)
    try:
        adapter.validate_request(redirect_uri=body.redirect_uri, scopes=body.scopes)
    except ValueError as exc:
        raise ApiError(400, "VALIDATION_ERROR", str(exc))

    client_id = os.getenv(f"{body.provider.upper()}_OAUTH_CLIENT_ID", "")
    if not client_id and settings.is_staging_or_prod:
        raise ApiError(503, "SERVICE_UNAVAILABLE", f"{body.provider} OAuth client_id is not configured")
    effective_client_id = client_id or f"dev-{body.provider}-client-id"

    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(24)
    code_verifier, code_challenge = generate_pkce_pair()
    auth_url = adapter.build_authorization_url(
        client_id=effective_client_id,
        redirect_uri=body.redirect_uri,
        scopes=body.scopes,
        state=state,
        nonce=nonce,
        code_challenge=code_challenge,
    )

    with db_session(tenant_id=ctx.tenant_id) as conn:
        conn.execute(
            """
            INSERT INTO oauth_states (id, tenant_id, user_id, provider, state_hash, code_verifier_enc, nonce, redirect_uri, scopes, expires_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid4()),
                ctx.tenant_id,
                ctx.user_id,
                body.provider,
                hash_token(state),
                encrypt_secret(code_verifier),
                nonce,
                body.redirect_uri,
                json.dumps(body.scopes),
                utc_after(hours=1),
                utc_now(),
            ),
        )
    return ok_response(request, {"authorization_url": auth_url, "state": state, "provider": body.provider})


def _google_oauth_browser_callback(code: str | None = None, state: str | None = None, error: str | None = None):
    """Complete the OAuth flow started by /integrations/connect when Google's
    consent screen redirects the user's browser here. Unauthenticated by
    necessity (the browser carries no session headers cross-site); the opaque
    state value is the proof, exactly as in any server-side OAuth callback.
    """
    import os

    from fastapi.responses import HTMLResponse

    def _page(title: str, detail: str, ok: bool) -> HTMLResponse:
        import html as _html

        color = "#1a7f37" if ok else "#b42318"
        # title/detail can carry attacker-chosen text (the ?error= query value), so escape both.
        return HTMLResponse(
            f"<html><body style='font-family:sans-serif;text-align:center;padding:60px'>"
            f"<h2 style='color:{color}'>{_html.escape(str(title))}</h2><p>{_html.escape(str(detail))}</p></body></html>",
            status_code=200 if ok else 400,
        )

    if error:
        return _page("Connection cancelled", f"Google returned: {error}", False)
    if not code or not state:
        return _page("Invalid callback", "Missing code or state parameter.", False)

    state_digest = hash_token(state)
    now = utc_now()
    # oauth_states is FORCE-RLS; locate the tenant that owns this state.
    with db_session() as scan_conn:
        tenant_rows = scan_conn.execute("SELECT id FROM tenants WHERE status = 'active'").fetchall()
    for trow in tenant_rows:
        tenant_id = str(trow["id"])
        with db_session(tenant_id=tenant_id) as conn:
            st = conn.execute(
                "SELECT * FROM oauth_states WHERE tenant_id = ? AND state_hash = ?",
                (tenant_id, state_digest),
            ).fetchone()
            if not st:
                continue
            if st["used_at"] is not None or is_past(st["expires_at"]):
                return _page("Link expired", "This consent link was already used or expired. Please start again from the app.", False)

            client_id = os.getenv("GOOGLE_OAUTH_CLIENT_ID", "")
            client_secret = os.getenv("GOOGLE_OAUTH_CLIENT_SECRET", "")
            if not client_id or not client_secret:
                return _page("Server not configured", "Google OAuth credentials are not configured on the server.", False)

            try:
                adapter = get_oauth_adapter("google")
                token_res = adapter.exchange_code(
                    client_id=client_id,
                    client_secret=client_secret,
                    code=code,
                    redirect_uri=st["redirect_uri"],
                    code_verifier=decrypt_secret(st["code_verifier_enc"]),
                )
            except Exception as exc:
                google_error = ""
                resp = getattr(exc, "response", None)
                if resp is not None:
                    try:
                        google_error = str(resp.json().get("error", ""))[:120]
                    except Exception:
                        google_error = resp.text[:120]
                log_event(
                    "integrations.google_callback.exchange_failed",
                    tenant_id=tenant_id,
                    exc_type=type(exc).__name__,
                    google_error=google_error or None,
                )
                detail = "Google did not complete the token exchange. Please try again."
                if google_error:
                    detail = f"Google did not complete the token exchange ({google_error}). Please try again."
                return _page("Connection failed", detail, False)

            conn.execute("UPDATE oauth_states SET used_at = ? WHERE id = ?", (now, st["id"]))
            conn_id = str(uuid4())
            conn.execute(
                """
                INSERT INTO tool_connections (id, tenant_id, provider, name, credential_ref, scopes, status, created_at, updated_at)
                VALUES (?, ?, 'google', 'Google Account', ?, ?, 'active', ?, ?)
                """,
                (conn_id, tenant_id, f"oauth_vault://{conn_id}", _scopes_param(st["scopes"]), now, now),
            )
            conn.execute(
                """
                INSERT INTO oauth_tokens (id, tenant_id, user_id, connection_id, provider, access_token_enc, refresh_token_enc, scopes, expires_at, rotated_at, created_at)
                VALUES (?, ?, ?, ?, 'google', ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid4()),
                    tenant_id,
                    str(st["user_id"]),
                    conn_id,
                    encrypt_secret(token_res["access_token"]),
                    encrypt_secret(token_res["refresh_token"]) if token_res.get("refresh_token") else None,
                    _scopes_param(st["scopes"]),
                    utc_after(seconds=int(token_res["expires_in"])) if token_res.get("expires_in") else None,
                    now,
                    now,
                ),
            )
            record_audit_event(
                conn,
                tenant_id=tenant_id,
                actor_type="user",
                actor_id=str(st["user_id"]),
                action="integration.oauth_connected",
                resource_type="tool_connection",
                resource_id=conn_id,
                outcome="success",
            )
            return _page("Gmail connected", "A30 can now send email from your Gmail address. You can close this tab.", True)
    return _page("Unknown state", "This consent link is not recognized. Please start again from the app.", False)


def _finish_oauth_callback(
    request: Request,
    body: OAuthCallbackRequest,
    ctx: TenantContext = Depends(require_perm("integration:write")),
):
    import os

    state_digest = hash_token(body.state)
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        st = conn.execute(
            "SELECT * FROM oauth_states WHERE tenant_id = ? AND user_id = ? AND state_hash = ?",
            (ctx.tenant_id, ctx.user_id, state_digest),
        ).fetchone()
        if not st or st["used_at"] is not None or is_past(st["expires_at"]):
            raise ApiError(401, "UNAUTHENTICATED", "Invalid, reused, or expired OAuth state")
        if st["redirect_uri"] != body.redirect_uri or st["provider"] != body.provider:
            raise ApiError(400, "VALIDATION_ERROR", "OAuth callback redirect_uri or provider mismatch")

        code_verifier = decrypt_secret(st["code_verifier_enc"])
        client_id = os.getenv(f"{body.provider.upper()}_OAUTH_CLIENT_ID", "")
        client_secret = os.getenv(f"{body.provider.upper()}_OAUTH_CLIENT_SECRET", "")
        if not client_id or not client_secret:
            raise ApiError(503, "SERVICE_UNAVAILABLE", f"{body.provider} OAuth credentials are not configured on server")

        adapter = get_oauth_adapter(body.provider)
        try:
            token_res = adapter.exchange_code(
                client_id=client_id,
                client_secret=client_secret,
                code=body.code,
                redirect_uri=body.redirect_uri,
                code_verifier=code_verifier,
            )
        except OAuthTokenError as exc:
            if exc.kind in ("invalid_grant", "rejected"):
                raise ApiError(400, "VALIDATION_ERROR", f"{body.provider} rejected the authorization code. Start the connection again.")
            raise ApiError(502, "SERVICE_UNAVAILABLE", f"{body.provider} is not reachable right now. Try again shortly.")

        conn.execute("UPDATE oauth_states SET used_at = ? WHERE id = ?", (now, st["id"]))
        conn_id = str(uuid4())
        conn.execute(
            """
            INSERT INTO tool_connections (id, tenant_id, provider, name, credential_ref, scopes, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 'active', ?, ?)
            """,
            (conn_id, ctx.tenant_id, body.provider, f"{body.provider.title()} Account", f"oauth_vault://{conn_id}", _scopes_param(st["scopes"]), now, now),
        )
        conn.execute(
            """
            INSERT INTO oauth_tokens (id, tenant_id, user_id, connection_id, provider, access_token_enc, refresh_token_enc, scopes, expires_at, rotated_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid4()),
                ctx.tenant_id,
                ctx.user_id,
                conn_id,
                body.provider,
                encrypt_secret(token_res["access_token"]),
                encrypt_secret(token_res["refresh_token"]) if token_res.get("refresh_token") else None,
                _scopes_param(st["scopes"]),
                utc_after(seconds=int(token_res["expires_in"])) if token_res.get("expires_in") else None,
                now,
                now,
            ),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="integration.oauth_connected",
            resource_type="tool_connection",
            resource_id=conn_id,
            outcome="success",
        )
    return ok_response(request, {"connection_id": conn_id, "provider": body.provider, "status": "active"})


def _revoke_oauth_integration(
    request: Request,
    integration_id: str,
    ctx: TenantContext = Depends(require_perm("integration:write")),
):
    integration_id = require_uuid(integration_id, "integration_id")
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        tc = conn.execute(
            "SELECT * FROM tool_connections WHERE id = ? AND tenant_id = ?",
            (integration_id, ctx.tenant_id),
        ).fetchone()
        if not tc:
            raise ApiError(404, "NOT_FOUND", "Integration not found")
        tok = conn.execute(
            "SELECT * FROM oauth_tokens WHERE connection_id = ? AND tenant_id = ? AND revoked_at IS NULL",
            (integration_id, ctx.tenant_id),
        ).fetchone()
        if tok:
            try:
                adapter = get_oauth_adapter(tc["provider"])
                adapter.revoke_token(token=decrypt_secret(tok["access_token_enc"]))
            except Exception as exc:  # noqa: BLE001 - disconnect still proceeds locally, but note the provider-side revoke failed
                log_event("integrations.revoke_failed", tenant_id=ctx.tenant_id, provider=str(tc["provider"]), error_type=type(exc).__name__)
            conn.execute("UPDATE oauth_tokens SET revoked_at = ? WHERE id = ?", (now, tok["id"]))
        conn.execute("UPDATE tool_connections SET status = 'revoked', updated_at = ? WHERE id = ?", (now, integration_id))
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="integration.revoked",
            resource_type="tool_connection",
            resource_id=integration_id,
            outcome="success",
        )
    return ok_response(request, {"id": integration_id, "status": "revoked"})

