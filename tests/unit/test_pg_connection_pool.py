from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app import db as app_db  # noqa: E402

URL = "postgresql://u:p@h/db"


class FakePool:
    instances: list = []
    fail_init = False

    def __init__(self, url, **kw):
        if FakePool.fail_init:
            raise RuntimeError("boom")
        self.url, self.kw = url, kw
        self.opened = self.closed = False
        self.got, self.put = [], []
        FakePool.instances.append(self)

    check_connection = staticmethod(lambda c: None)

    def open(self, wait=False):
        self.opened = True

    def getconn(self):
        c = object()
        self.got.append(c)
        return c

    def putconn(self, c):
        self.put.append(c)

    def close(self):
        self.closed = True


@pytest.fixture(autouse=True)
def _pool_env(monkeypatch):
    FakePool.instances, FakePool.fail_init = [], False
    app_db.close_pools()
    monkeypatch.setattr(app_db, "ConnectionPool", FakePool)
    monkeypatch.setattr(app_db, "psycopg", type("P", (), {"connect": staticmethod(lambda u, **k: ("direct", k))})())
    for k in ("DB_POOL_ENABLED", "DB_POOL_MAX_SIZE", "DB_POOL_MIN_SIZE", "DB_POOL_TIMEOUT_SECONDS"):
        monkeypatch.delenv(k, raising=False)
    yield
    app_db.close_pools()


def test_small_defaults_and_single_pool_per_url():
    a = app_db.get_connection(URL)
    b = app_db.get_connection(URL)
    assert len(FakePool.instances) == 1
    pool = FakePool.instances[0]
    assert pool.opened and pool.kw["max_size"] == 5 and pool.kw["min_size"] == 1
    assert pool.kw["kwargs"]["connect_timeout"] == 10
    assert pool.got == [a._conn, b._conn]


def test_close_returns_connection_to_pool_once():
    c = app_db.get_connection(URL)
    c.close()
    c.close()
    assert FakePool.instances[0].put == [c._conn] * 1


def test_env_sizes_clamped(monkeypatch):
    monkeypatch.setenv("DB_POOL_MAX_SIZE", "999")
    monkeypatch.setenv("DB_POOL_MIN_SIZE", "abc")
    app_db.get_connection(URL)
    assert FakePool.instances[0].kw["max_size"] == 50
    assert FakePool.instances[0].kw["min_size"] == 1


def test_disabled_by_env_uses_direct(monkeypatch):
    monkeypatch.setenv("DB_POOL_ENABLED", "false")
    c = app_db.get_connection(URL)
    assert c._conn[0] == "direct" and not FakePool.instances


def test_pooled_false_bypasses_pool():
    c = app_db.get_connection(URL, pooled=False)
    assert c._conn[0] == "direct" and not FakePool.instances


def test_pool_init_failure_falls_back_once():
    FakePool.fail_init = True
    c = app_db.get_connection(URL)
    assert c._conn[0] == "direct"
    FakePool.fail_init = False
    assert app_db.get_connection(URL)._conn[0] == "direct"  # remembered, no retry storm


def test_close_pools_closes_and_resets():
    app_db.get_connection(URL)
    pool = FakePool.instances[0]
    app_db.close_pools()
    assert pool.closed
    app_db.get_connection(URL)
    assert len(FakePool.instances) == 2


def test_sqlite_never_uses_pool(tmp_path):
    c = app_db.get_connection(f"sqlite:///{tmp_path}/x.db")
    assert c.dialect == "sqlite" and not FakePool.instances
    c.close()
