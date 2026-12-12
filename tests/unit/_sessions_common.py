"""Shared helpers for the wave5 session tests (S04-S08)."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

PW = "Strong-W5-Password-2026!"


def make_db() -> tuple[str, str]:
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    f.close()
    return f.name, f"sqlite:///{f.name}"


def register(client, slug: str) -> str:
    email = f"{slug}@example.test"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": PW, "display_name": slug, "tenant_name": f"{slug} WS", "tenant_slug": f"{slug}-ws"})
    assert r.status_code == 201, r.text
    return email


def login(app, email: str, password: str = PW) -> dict:
    from fastapi.testclient import TestClient

    r = TestClient(app, raise_server_exceptions=False).post("/api/v1/auth/session", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    return {"h": {"Authorization": f"Bearer {d['access_token']}"}, "refresh": d["refresh_token"], "access": d["access_token"]}


def with_cookie(s: dict) -> dict:
    return {**s["h"], "Cookie": f"ai_refresh_token={s['refresh']}"}
