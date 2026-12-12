"""Real client IP behind Render/Cloudflare and per-user keys for costly routes.

Covers: CF-Connecting-IP is used only from a private/loopback socket peer, X-Forwarded-For is
ignored (spoofable), garbage falls back to the socket address, separate callers get separate
buckets, a spoofed extra header cannot dodge a limit, and chat/upload limits key on the user.
"""
from __future__ import annotations

import dataclasses
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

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
from app.client_ip import client_ip, user_key  # noqa: E402
from app.route_limits import match_route_limit, route_limiter  # noqa: E402
from app.security import create_access_token  # noqa: E402


class _CI(dict):
    """Case-insensitive like starlette's Headers."""

    def __init__(self, d):
        super().__init__({k.lower(): v for k, v in d.items()})

    def get(self, k, default=None):
        return super().get(k.lower(), default)


def req(peer: str | None, headers: dict | None = None, cookies: dict | None = None):
    return SimpleNamespace(
        client=SimpleNamespace(host=peer) if peer else None,
        headers=_CI(headers or {}),
        cookies=cookies or {},
    )


def test_disabled_outside_prod_uses_socket(monkeypatch):
    monkeypatch.delenv("TRUST_CLIENT_IP_HEADER", raising=False)
    monkeypatch.setenv("APP_ENV", "development")
    assert client_ip(req("10.0.0.5", {"CF-Connecting-IP": "203.0.113.9"})) == "10.0.0.5"


def test_prod_uses_cf_header_from_private_peer(monkeypatch):
    monkeypatch.delenv("TRUST_CLIENT_IP_HEADER", raising=False)
    monkeypatch.setenv("APP_ENV", "production")
    assert client_ip(req("10.0.0.5", {"CF-Connecting-IP": "203.0.113.9"})) == "203.0.113.9"
    assert client_ip(req("127.0.0.1", {"CF-Connecting-IP": "203.0.113.9"})) == "203.0.113.9"


def test_two_forwarded_clients_get_distinct_keys(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    a = client_ip(req("10.0.0.5", {"CF-Connecting-IP": "203.0.113.9"}))
    b = client_ip(req("10.0.0.5", {"CF-Connecting-IP": "198.51.100.7"}))
    assert a != b


def test_x_forwarded_for_is_never_trusted(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    spoof = {"X-Forwarded-For": "1.2.3.4, 5.6.7.8", "X-Real-IP": "1.2.3.4", "Forwarded": "for=1.2.3.4"}
    assert client_ip(req("10.0.0.5", spoof)) == "10.0.0.5"
    # with the trusted header present, extra spoofed headers change nothing
    assert client_ip(req("10.0.0.5", {**spoof, "CF-Connecting-IP": "203.0.113.9"})) == "203.0.113.9"


def test_public_peer_gets_no_trust_and_garbage_falls_back(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    assert client_ip(req("8.8.8.8", {"CF-Connecting-IP": "203.0.113.9"})) == "8.8.8.8"
    assert client_ip(req("10.0.0.5", {"CF-Connecting-IP": "not-an-ip"})) == "10.0.0.5"
    assert client_ip(req("10.0.0.5", {"CF-Connecting-IP": "1.2.3.4, 5.6.7.8"})) == "10.0.0.5"
    assert client_ip(req("10.0.0.5")) == "10.0.0.5"
    assert client_ip(req(None)) == "unknown"
    assert client_ip(req("testclient", {"CF-Connecting-IP": "203.0.113.9"})) == "testclient"


def test_ipv6_bucketed_by_64(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    a = client_ip(req("10.0.0.5", {"CF-Connecting-IP": "2001:db8:1:2::1"}))
    b = client_ip(req("10.0.0.5", {"CF-Connecting-IP": "2001:db8:1:2:ffff::9"}))
    c = client_ip(req("10.0.0.5", {"CF-Connecting-IP": "2001:db8:1:3::1"}))
    assert a == b and a != c


def test_env_override_and_disable(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("TRUST_CLIENT_IP_HEADER", "")
    assert client_ip(req("10.0.0.5", {"CF-Connecting-IP": "203.0.113.9"})) == "10.0.0.5"
    monkeypatch.setenv("TRUST_CLIENT_IP_HEADER", "X-Client-IP")
    assert client_ip(req("10.0.0.5", {"X-Client-IP": "203.0.113.9"})) == "203.0.113.9"


def test_every_ip_read_goes_through_helper():
    src = (ROOT_DIR / "apps/api/app/main.py").read_text() + (ROOT_DIR / "apps/api/app/device_pairing.py").read_text()
    assert "request.client.host" not in src


def _limited_client(monkeypatch, peer="10.9.9.9"):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setattr(api_main, "settings", dataclasses.replace(api_main.settings, app_env="production"))
    monkeypatch.setattr(api_main.api_rate_limiter, "allow", lambda key, **kw: (True, 0))
    route_limiter.reset()
    return TestClient(api_main.app, client=(peer, 5000), raise_server_exceptions=False)


def test_limit_is_per_forwarded_client_not_per_proxy(monkeypatch):
    client = _limited_client(monkeypatch)
    limit = match_route_limit("POST", "/api/v1/chat/tts").per_minute
    a = {"CF-Connecting-IP": "203.0.113.9"}
    for _ in range(limit):
        assert client.post("/api/v1/chat/tts", json={}, headers=a).status_code != 429
    assert client.post("/api/v1/chat/tts", json={}, headers=a).status_code == 429
    # a different client behind the same proxy is not locked out
    assert client.post("/api/v1/chat/tts", json={}, headers={"CF-Connecting-IP": "198.51.100.7"}).status_code != 429


def test_spoofed_extra_header_cannot_dodge_limit(monkeypatch):
    client = _limited_client(monkeypatch)
    limit = match_route_limit("POST", "/api/v1/chat/tts").per_minute
    a = {"CF-Connecting-IP": "203.0.113.9"}
    for _ in range(limit):
        client.post("/api/v1/chat/tts", json={}, headers=a)
    for i in range(5):
        r = client.post(
            "/api/v1/chat/tts", json={}, headers={**a, "X-Forwarded-For": f"9.9.9.{i}", "X-Real-IP": f"8.8.8.{i}"}
        )
        assert r.status_code == 429


def _token(sub: str) -> str:
    return create_access_token({"sub": sub, "tenant_id": "t1", "role": "member"})


def test_user_key_reads_bearer_and_cookie_and_rejects_forged():
    tok = _token("u-1")
    assert user_key(req("10.0.0.1", {"Authorization": f"Bearer {tok}"})) == "user:u-1"
    assert user_key(req("10.0.0.1", cookies={"ai_access_token": tok})) == "user:u-1"
    assert user_key(req("10.0.0.1", {"Authorization": "Bearer a.b.c"})) is None
    assert user_key(req("10.0.0.1")) is None


def test_chat_send_limit_keys_on_user_not_ip(monkeypatch):
    client = _limited_client(monkeypatch)
    path = "/api/v1/conversations/6f9619ff-8b86-d011-b42d-00c04fc964ff/messages"
    limit = match_route_limit("POST", path).per_minute
    ha = {"Authorization": f"Bearer {_token('user-a')}", "CF-Connecting-IP": "203.0.113.9"}
    for _ in range(limit):
        assert client.post(path, json={}, headers=ha).status_code != 429
    assert client.post(path, json={}, headers=ha).status_code == 429
    # same user from a NEW ip is still limited (rotating IPs does not help)
    assert client.post(path, json={}, headers={**ha, "CF-Connecting-IP": "198.51.100.77"}).status_code == 429
    # another user on the SAME ip is not throttled by user-a
    hb = {"Authorization": f"Bearer {_token('user-b')}", "CF-Connecting-IP": "203.0.113.9"}
    assert client.post(path, json={}, headers=hb).status_code != 429
    # unauthenticated callers still fall back to the IP bucket
    anon = {"CF-Connecting-IP": "192.0.2.50"}
    for _ in range(limit):
        client.post(path, json={}, headers=anon)
    assert client.post(path, json={}, headers=anon).status_code == 429
