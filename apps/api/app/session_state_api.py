"""W12: GET /api/v1/auth/session-state — an always-200 authentication probe.

Why: on the Render deployment the web app and API are different origins, so the
JS-readable a30_session_hint cookie (session_hint_mw.py) is invisible to the web
page and boot gating works through the localStorage Bearer tokens only. A browser
holding a valid HttpOnly cookie session but no stored tokens (site data cleared
for the web origin, fresh profile) would look "never logged in" and skip straight
to the login screen — a regression from the old boot, where /me succeeded via the
cookie. This endpoint lets the web boot ask "could a session exist?" without any
401 (browsers log network 401s in the console regardless of JS handling).

It lives under /api/v1/auth/ so the ai_refresh_token cookie (Path=/api/v1/auth)
is sent. "authenticated" means an access or refresh cookie verifies by signature
and expiry; membership/lockout checks stay with /me, which remains authoritative.
No DB access, no CSRF requirement (safe GET), no token rotation.
"""

from __future__ import annotations

from fastapi import Request

from app.security import decode_access_token, decode_refresh_token


def _has_verifiable_session(request: Request) -> bool:
    access = request.cookies.get("ai_access_token")
    if access and decode_access_token(access):
        return True
    # Access tokens live 15 minutes, refresh tokens 30 days: an expired access
    # cookie with a live refresh cookie still means the client can restore the
    # session silently, so report true and let /me + the refresh chain decide.
    refresh = request.cookies.get("ai_refresh_token")
    if refresh and decode_refresh_token(refresh):
        return True
    return False


def register_session_state(app) -> None:
    @app.get("/api/v1/auth/session-state", summary="Probe whether a session cookie verifies (always 200)", tags=["Auth"])
    async def session_state(request: Request) -> dict:
        return {"data": {"authenticated": _has_verifiable_session(request)}}
