"""S21: the per-route limit table covers auth login, email code, upload, voice and chat send; 429 plus Retry-After."""
from __future__ import annotations

import dataclasses
import os
import sys
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

_f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_f.close()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_f.name}")

from fastapi.testclient import TestClient  # noqa: E402
from app import main as api_main  # noqa: E402
from app.route_limits import ROUTE_LIMITS, match_route_limit, route_limiter  # noqa: E402

REQUIRED = {
    "auth_login": ("POST", "/api/v1/auth/session"),
    "email_code_request": ("POST", "/api/v1/auth/email-code/request"),
    "email_code_verify": ("POST", "/api/v1/auth/email-code/verify"),
    "upload_document": ("POST", "/api/v1/documents/upload"),
    "upload_chat_image": ("POST", "/api/v1/chat/attachments"),
    "voice_transcribe": ("POST", "/api/v1/chat/transcribe"),
    "voice_tts": ("POST", "/api/v1/chat/tts"),
    "chat_send": ("POST", "/api/v1/conversations/6f9619ff-8b86-d011-b42d-00c04fc964ff/messages"),
}


def test_every_listed_route_is_covered():
    assert {r.name for r in ROUTE_LIMITS} == set(REQUIRED)
    for name, (method, path) in REQUIRED.items():
        rl = match_route_limit(method, path)
        assert rl is not None and rl.name == name, name
        assert rl.per_minute >= 10  # never below normal use
    assert match_route_limit("GET", "/api/v1/chat/tts") is None
    assert match_route_limit("POST", "/api/v1/conversations/x/messages/extra") is None


def test_429_with_retry_after_in_production(monkeypatch):
    monkeypatch.setattr(api_main, "settings", dataclasses.replace(api_main.settings, app_env="production"))
    monkeypatch.setattr(api_main.api_rate_limiter, "allow", lambda key, **kw: (True, 0))
    route_limiter.reset()
    client = TestClient(api_main.app)
    limit = match_route_limit("POST", "/api/v1/chat/tts").per_minute
    for _ in range(limit):
        assert client.post("/api/v1/chat/tts", json={}).status_code != 429
    r = client.post("/api/v1/chat/tts", json={})
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) >= 1
    body = r.json()
    assert body["error"]["code"] == "RATE_LIMITED"
    # another route is unaffected
    assert client.get("/api/v1/public/status").status_code == 200
    route_limiter.reset()


def test_not_enforced_in_development():
    route_limiter.reset()
    client = TestClient(api_main.app)
    limit = match_route_limit("POST", "/api/v1/chat/tts").per_minute
    for _ in range(limit + 3):
        assert client.post("/api/v1/chat/tts", json={}).status_code != 429
    route_limiter.reset()
