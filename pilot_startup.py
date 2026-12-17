"""Shared fail-closed ASGI startup latch for the Rex host profiles."""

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
