"""W12: pure-ASGI middleware that maintains a lightweight, JS-readable session hint cookie.

Problem: a logged-out visitor's boot fires /me, /users/me/preferences and
/auth/refresh, and every one 401s. Browsers log network 401s in the console no
matter how the JS catches them, so the only way to silence them is to not send
the requests. The web app cannot gate on localStorage tokens alone because
cookie-based sessions exist with no stored tokens (see apps/web/src/api/client.ts).

Design: whenever a response sets the real ai_access_token cookie (login,
register, refresh, Google handoff), also set a30_session_hint=1 — a non-HttpOnly
cookie with no sensitive content. Whenever a response deletes ai_access_token
(logout), delete the hint too. The hint is a UX optimization only, never a
security boundary: the server stays authoritative, and a stale hint just costs
one 401 cycle that then clears it.
"""

from __future__ import annotations

from app.config import settings

HINT_COOKIE = b"a30_session_hint"
ACCESS_COOKIE_PREFIX = b"ai_access_token="
_MAX_AGE_ZERO = b"max-age=0"


def _hint_set_value() -> bytes:
    parts = [
        b"a30_session_hint=1",
        b"Max-Age=" + str(settings.refresh_token_ttl_seconds).encode(),
        b"Path=/",
        b"SameSite=" + str(settings.cookie_samesite).encode(),
    ]
    if settings.effective_cookie_secure:
        parts.append(b"Secure")
    return b"; ".join(parts)


def _hint_delete_value() -> bytes:
    parts = [
        b'a30_session_hint=""',
        b"expires=Thu, 01 Jan 1970 00:00:00 GMT",
        b"Max-Age=0",
        b"Path=/",
        b"SameSite=" + str(settings.cookie_samesite).encode(),
    ]
    if settings.effective_cookie_secure:
        parts.append(b"Secure")
    return b"; ".join(parts)


class SessionHintMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                access_set = False
                access_deleted = False
                for key, value in headers:
                    if key.lower() != b"set-cookie" or not value.startswith(ACCESS_COOKIE_PREFIX):
                        continue
                    if _MAX_AGE_ZERO in value.lower():
                        access_deleted = True
                    else:
                        access_set = True
                if access_set:
                    headers.append((b"set-cookie", _hint_set_value()))
                elif access_deleted:
                    headers.append((b"set-cookie", _hint_delete_value()))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_wrapper)


def register_session_hint(app) -> None:
    app.add_middleware(SessionHintMiddleware)
