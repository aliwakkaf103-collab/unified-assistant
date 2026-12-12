"""S10: pure-ASGI middleware that adds baseline security headers to every API response."""

from __future__ import annotations

BASE_HEADERS = {
    b"x-content-type-options": b"nosniff",
    b"x-frame-options": b"DENY",
    b"referrer-policy": b"strict-origin-when-cross-origin",
    b"strict-transport-security": b"max-age=31536000; includeSubDomains",
    b"permissions-policy": b"camera=(), geolocation=(), microphone=()",
}
API_CSP = b"default-src 'none'; frame-ancestors 'none'"
DOCS_PREFIXES = ("/api/v1/docs", "/api/v1/redoc")  # Swagger UI loads scripts, so no strict CSP there


class SecurityHeadersMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {k.lower() for k, _ in headers}
                extra = dict(BASE_HEADERS)
                if not path.startswith(DOCS_PREFIXES):
                    extra[b"content-security-policy"] = API_CSP
                if path.startswith("/api/") and not path.startswith(DOCS_PREFIXES):
                    extra[b"cache-control"] = b"no-store"  # API answers are per-owner data: never kept by a shared cache
                for k, v in extra.items():
                    if k not in present:
                        headers.append((k, v))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_wrapper)
