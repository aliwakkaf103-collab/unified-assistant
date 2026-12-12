from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app import db as app_db  # noqa: E402


def _capture(monkeypatch, url, env=None):
    seen = {}

    class _Fake:
        def connect(self, u, **kw):
            seen["url"], seen["kw"] = u, kw
            return object()

    monkeypatch.setattr(app_db, "psycopg", _Fake())
    monkeypatch.setenv("DB_POOL_ENABLED", "false")
    if env is not None:
        monkeypatch.setenv("DB_CONNECT_TIMEOUT_SECONDS", env)
    else:
        monkeypatch.delenv("DB_CONNECT_TIMEOUT_SECONDS", raising=False)
    app_db.get_connection(url)
    return seen


def test_default_connect_timeout(monkeypatch):
    assert _capture(monkeypatch, "postgresql://u:p@h/db")["kw"]["connect_timeout"] == 10


def test_env_override_clamped_and_garbage_falls_back(monkeypatch):
    assert _capture(monkeypatch, "postgresql://u:p@h/db", "3")["kw"]["connect_timeout"] == 3
    assert _capture(monkeypatch, "postgresql://u:p@h/db", "9999")["kw"]["connect_timeout"] == 120
    assert _capture(monkeypatch, "postgresql://u:p@h/db", "abc")["kw"]["connect_timeout"] == 10


def test_url_timeout_respected(monkeypatch):
    assert "connect_timeout" not in _capture(monkeypatch, "postgresql://u:p@h/db?connect_timeout=2")["kw"]
