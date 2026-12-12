"""S29: /api/v1/readyz reports db, worker heartbeat age and llm key presence without failing readiness."""
from __future__ import annotations

import os
import sys
import tempfile
import time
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
from app import system_api as api_sys  # noqa: E402
from app import readiness  # noqa: E402


class FakeRedis:
    def __init__(self, value=None, fail=False):
        self.value, self.fail = value, fail

    def get(self, key):
        if self.fail:
            raise ConnectionError("down")
        return self.value


def test_age_none_without_heartbeat_or_redis():
    assert readiness.worker_heartbeat_age_seconds(FakeRedis(None)) is None
    assert readiness.worker_heartbeat_age_seconds(FakeRedis(fail=True)) is None


def test_age_from_heartbeat():
    age = readiness.worker_heartbeat_age_seconds(FakeRedis(str(time.time() - 30)))
    assert 29 <= age <= 32


def test_readyz_ready_with_degraded_fields_and_no_key_leak(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(api_sys, "worker_heartbeat_age_seconds", lambda: None)
    r = TestClient(api_main.app).get("/api/v1/readyz")
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["status"] == "ready" and d["db"] == "ok"
    assert d["worker_heartbeat_age_seconds"] is None and d["llm_key_present"] is False
    assert d["degraded"] == ["worker", "llm"]


def test_readyz_healthy_and_key_value_never_returned(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-secret-value-123")
    monkeypatch.setattr(api_sys, "worker_heartbeat_age_seconds", lambda: 12)
    r = TestClient(api_main.app).get("/api/v1/readyz")
    d = r.json()["data"]
    assert d["llm_key_present"] is True and d["worker_heartbeat_age_seconds"] == 12 and d["degraded"] == []
    assert "sk-test-secret-value-123" not in r.text


def test_readyz_503_when_db_down(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("db down")

    monkeypatch.setattr(api_sys, "db_session", boom)
    monkeypatch.setattr(api_sys, "_READYZ_DB_OK_AT", 0.0)
    r = TestClient(api_main.app).get("/api/v1/readyz")
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "SERVICE_UNAVAILABLE"


def test_readyz_caches_db_ping(monkeypatch):
    calls = []

    class Conn:
        def execute(self, *_a, **_k):
            calls.append(1)
            return self

        def fetchone(self):
            return (1,)

    class Ctx:
        def __enter__(self):
            return Conn()

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(api_sys, "db_session", lambda **k: Ctx())
    monkeypatch.setattr(api_sys, "_READYZ_DB_OK_AT", 0.0)
    c = TestClient(api_main.app)
    assert c.get("/api/v1/readyz").status_code == 200
    assert c.get("/api/v1/readyz").status_code == 200
    assert len(calls) == 1
