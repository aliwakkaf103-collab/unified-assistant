"""S20: pure-ASGI request body size cap. Over-limit bodies get 413 REQUEST_TOO_LARGE in the standard error envelope."""

from __future__ import annotations

import json
from uuid import uuid4

from app.envelope import SCHEMA_VERSION

MIB = 1024 * 1024
DEFAULT_MAX_BODY_BYTES = 1 * MIB  # ordinary JSON routes
# Upload routes carry base64 payloads; caps sit just above the per-route payload limits enforced in the handlers.
ROUTE_MAX_BODY_BYTES = {
    "/api/v1/documents/upload": 28 * MIB,  # 20 MB file -> ~26.7 MB base64
    "/api/v1/chat/transcribe": 34 * MIB,  # audio_base64 field max is 32,000,000 chars
    "/api/v1/chat/attachments": 6 * MIB,  # 4 MiB image -> ~5.4 MiB base64
}
BODY_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def max_body_for(path: str) -> int:
    return ROUTE_MAX_BODY_BYTES.get(path.rstrip("/") or "/", DEFAULT_MAX_BODY_BYTES)


class BodySizeLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method", "GET") not in BODY_METHODS:
            await self.app(scope, receive, send)
            return
        limit = max_body_for(scope.get("path", ""))
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        declared = headers.get(b"content-length")
        if declared is not None:
            try:
                if int(declared) > limit:
                    await self._reject(scope, send, limit, headers)
                    return
            except ValueError:
                pass
        if declared is not None:
            await self.app(scope, receive, send)
            return
        # No usable Content-Length (chunked): buffer up to the cap, reject if exceeded, else replay.
        chunks: list[dict] = []
        seen = 0
        while True:
            message = await receive()
            if message["type"] != "http.request":
                chunks.append(message)
                break
            seen += len(message.get("body", b""))
            if seen > limit:
                await self._reject(scope, send, limit, headers)
                return
            chunks.append(message)
            if not message.get("more_body", False):
                break
        replay = iter(chunks)

        async def replay_receive():
            try:
                return next(replay)
            except StopIteration:
                return await receive()

        await self.app(scope, replay_receive, send)

    async def _reject(self, scope, send, limit, headers):
        rid = headers.get(b"x-request-id", b"").decode("latin-1")[:64] or str(uuid4())
        body = json.dumps(
            {
                "error": {
                    "code": "REQUEST_TOO_LARGE",
                    "message": f"Request body exceeds the {limit // 1024} KiB limit for this route",
                    "details": {"max_bytes": limit},
                },
                "meta": {"request_id": rid, "schema_version": SCHEMA_VERSION},
            }
        ).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                    (b"connection", b"close"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
