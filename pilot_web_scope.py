"""Fail-closed HTTP boundary for the isolated Rex Web chat deployment only."""
from __future__ import annotations

import re

_WEBHOOK = re.compile(r"/api/v1/channels/telegram/webhook/[a-z0-9][a-z0-9-]{2,62}\Z")
_UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
_CONVERSATION = re.compile(rf"/api/v1/conversations/{_UUID}(?P<suffix>/messages|/read|/pin|/export)?\Z")
_PROJECT = re.compile(rf"/api/v1/projects/{_UUID}\Z")
_READ = frozenset({
    "/api/v1/auth/session-state", "/api/v1/me", "/api/v1/projects", "/api/v1/conversations", "/api/v1/conversations/search",
    "/api/v1/notifications",  # browser startup fetches it with projects and conversations
    "/api/v1/public/status", "/api/v1/health/live", "/api/v1/health/ready", "/api/v1/livez", "/api/v1/readyz",
})
_WRITE = frozenset({
    "/api/v1/auth/session", "/api/v1/auth/logout", "/api/v1/auth/refresh",
    "/api/v1/auth/password-reset/confirm", "/api/v1/conversations",
})


def permits(method: str, path: str) -> bool:
    if path in _READ:
        return method == "GET" or path in _WRITE and method == "POST"
    if path in _WRITE:
        return method == "POST"
    if _WEBHOOK.fullmatch(path):
        # Independent outer PilotIngress verifies Telegram secret, private sender/chat and shape.
        return method == "POST"
    if _PROJECT.fullmatch(path):
        return method == "GET"
    match = _CONVERSATION.fullmatch(path)
    if match:
        suffix = match.group("suffix")
        return method in {None: {"PATCH", "DELETE"}, "/messages": {"GET", "POST"}, "/read": {"POST"},
                          "/pin": {"POST"}, "/export": {"GET"}}[suffix]
    return False


class PilotWebScope:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        if path != "/api" and not path.startswith("/api/"):
            return await self.app(scope, receive, send)
        if permits(scope.get("method", ""), path):
            return await self.app(scope, receive, send)
        if path in ("/api/v1/auth/register", "/api/v1/auth/register/code"):
            body = b'{"error":{"code":"REGISTRATION_CLOSED","message":"Public registration is closed."}}'
        else:
            body = b'{"error":{"code":"PILOT_CHAT_ONLY","message":"This route is not available in the private Rex chat pilot."}}'
        await send({"type":"http.response.start", "status": 403, "headers": [(b"cache-control", b"no-store"),
                     (b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type":"http.response.body", "body": body})
