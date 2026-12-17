"""Host-only Telegram gate. This module sits outside the reviewed Wave 78 app."""
from contextlib import asynccontextmanager
import hmac
import json
import os
import re

_ROUTE = "/api/v1/channels/telegram/webhook"
_MAX_BODY = 100_000


class PilotIngress:
    def __init__(self, app, owner: str, secret: str):
        self.app = app
        self.owner = int(owner) if re.fullmatch(r"[1-9][0-9]{0,15}", owner) else None
        self.secret = secret.encode() if re.fullmatch(r"[A-Za-z0-9_-]{32,256}", secret) else None

    @staticmethod
    async def _respond(send, status):
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"cache-control", b"no-store"), (b"content-length", b"0")]})
        await send({"type": "http.response.body", "body": b""})

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        if path != _ROUTE and not path.startswith(_ROUTE + "/"):
            return await self.app(scope, receive, send)
        if self.owner is None or self.secret is None:
            return await self._respond(send, 503)
        secrets = [v for k, v in scope.get("headers", ()) if k.lower() == b"x-telegram-bot-api-secret-token"]
        if scope.get("method") != "POST" or len(secrets) != 1 or not hmac.compare_digest(secrets[0], self.secret):
            return await self._respond(send, 401)
        body = bytearray()
        while True:
            msg = await receive()
            if msg.get("type") != "http.request":
                return
            part = msg.get("body", b"")
            if len(body) + len(part) > _MAX_BODY:
                return await self._respond(send, 413)
            body.extend(part)
            if not msg.get("more_body", False):
                break
        if not self._allows(body):
            # Acknowledge Telegram transport only. Nothing reaches the app or the chat.
            return await self._respond(send, 200)
        payload = bytes(body)
        delivered = False

        async def replay():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": payload, "more_body": False}

        return await self.app(scope, replay, send)

    def _allows(self, body):
        def no_duplicates(pairs):
            out = {}
            for key, value in pairs:
                if key in out:
                    raise ValueError("duplicate key")
                out[key] = value
            return out

        try:
            update = json.loads(body, object_pairs_hook=no_duplicates)
        except (ValueError, RecursionError):
            return False
        if not isinstance(update, dict) or set(update) != {"update_id", "message"}:
            return False
        update_id = update["update_id"]
        msg = update["message"]
        if type(update_id) is not int or not 0 <= update_id < 2**63 or not isinstance(msg, dict):
            return False
        actor = msg.get("from")
        chat = msg.get("chat")
        if not isinstance(actor, dict) or not isinstance(chat, dict):
            return False
        return (type(actor.get("id")) is int and actor["id"] == self.owner
                and actor.get("is_bot") is False
                and type(chat.get("id")) is int and chat["id"] == self.owner
                and chat.get("type") == "private"
                and isinstance(msg.get("text"), str) and bool(msg["text"].strip())
                and not any(key in msg for key in ("sender_chat", "via_bot", "external_reply", "forward_origin",
                                                   "forward_date", "forward_from", "forward_from_chat", "forward_sender_name",
                                                   "is_automatic_forward", "business_connection_id")))


class PilotStartupGate:
    """Do not serve requests if an adapter skips or fails ASGI startup."""

    def __init__(self, app, state):
        self.app = app
        self.state = state

    async def _run_lifespan(self, scope, receive, send):
        self.state.rex_startup_ready = False

        async def observe_receive():
            message = await receive()
            if message['type'] in {'lifespan.startup', 'lifespan.shutdown'}:
                self.state.rex_startup_ready = False
            return message

        async def observe_send(message):
            if message['type'] != 'lifespan.startup.complete':
                self.state.rex_startup_ready = False
            await send(message)
            # A failed or suspended acknowledgement is not completed startup.
            if message['type'] == 'lifespan.startup.complete':
                self.state.rex_startup_ready = True

        try:
            await self.app(scope, observe_receive, observe_send)
        finally:
            self.state.rex_startup_ready = False

    async def __call__(self, scope, receive, send):
        if scope['type'] == 'lifespan':
            return await self._run_lifespan(scope, receive, send)
        if getattr(self.state, "rex_startup_ready", False) is not True:
            if scope["type"] == "http":
                body = b'{"error":{"code":"PILOT_NOT_READY","message":"Rex startup has not completed."}}'
                await send({"type": "http.response.start", "status": 503, "headers": [
                    (b"content-type", b"application/json"), (b"cache-control", b"no-store"),
                    (b"content-length", str(len(body)).encode()),
                ]})
                await send({"type": "http.response.body", "body": b"" if scope.get("method") == "HEAD" else body})
                return
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1013})
                return
        await self.app(scope, receive, send)


# Apply before importing the shared app: both the container and Vercel must
# enter the same restricted profile, even with conflicting ambient flags.
_PILOT_FLAGS = {
    "A30_REX_PRIVATE_CHAT_ONLY": "1",
    "A30_TEXT_ONLY_PILOT": "true",
    "A30_LOCKDOWN": "true",
    "A30_REQUIRE_REGISTRATION_CODE": "true",
    "A30_PILOT_DURABLE_TELEGRAM": "true",
    "A30_PILOT_RECEIPT_STORE": "postgres",
    "A30_WORKER_DISABLED": "true",
    "A30_EMBEDDED_WORKER": "false",
    "A30_PUBLIC_PROVIDER_LOOKUPS": "false",
    "A30_MONITORS_ENABLED": "false",
}


def create_app():
    from pilot_web_scope import PilotWebScope

    from app.config import require_rex_receipt_mode

    require_rex_receipt_mode()
    os.environ.update(_PILOT_FLAGS)
    from app.main import app

    if not getattr(app.state, "rex_pilot_installed", False):
        from app.telegram_pilot_pg import require_receipt_schema

        app_lifespan = app.router.lifespan_context
        app.state.rex_startup_ready = False

        @asynccontextmanager
        async def pilot_lifespan(instance):
            require_receipt_schema()
            async with app_lifespan(instance) as state:
                try:
                    yield state
                finally:
                    # Close before the shared app tears down its worker and DB pools,
                    # even if the server never sends a normal shutdown event.
                    instance.state.rex_startup_ready = False

        app.router.lifespan_context = pilot_lifespan
        app.add_middleware(PilotWebScope)
        app.add_middleware(PilotIngress, owner=os.getenv("A30_PILOT_TELEGRAM_OWNER_ID", ""),
                           secret=os.getenv("TELEGRAM_WEBHOOK_SECRET", ""))
        app.add_middleware(PilotStartupGate, state=app.state)
        app.state.rex_pilot_installed = True
    return app
