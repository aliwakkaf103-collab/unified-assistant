from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.db import SQLITE_DDL  # noqa: E402
from app.main import _load_active_memory_items  # noqa: E402


def _conn(n_active=7):
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(SQLITE_DDL)
    cols = [r[1] for r in c.execute("PRAGMA table_info(memory_items)") if r[3] and r[4] is None and not r[5]]
    c.execute("PRAGMA foreign_keys = OFF")
    for i in range(n_active + 2):
        vals = {k: "x" for k in cols}
        vals.update(id=f"m{i}", tenant_id="t", status="active" if i < n_active else "candidate", updated_at=f"2026-12-03T00:00:{i:02d}Z", content=f"c{i}", subject="s")
        for k in cols:
            if k in ("confidence",):
                vals[k] = 0.5
        keys = list(vals)
        c.execute(f"INSERT INTO memory_items ({','.join(keys)}) VALUES ({','.join('?' for _ in keys)})", [vals[k] for k in keys])
    return c


class _W:
    def __init__(self, c):
        self.c = c

    def execute(self, sql, params=()):
        return self.c.execute(sql, params)


def test_default_returns_all_active_only(monkeypatch):
    monkeypatch.delenv("MEMORY_CURATION_ACTIVE_LIMIT", raising=False)
    rows = _load_active_memory_items(_W(_conn()), "t")
    assert len(rows) == 7


def test_limit_keeps_most_recent(monkeypatch):
    monkeypatch.setenv("MEMORY_CURATION_ACTIVE_LIMIT", "3")
    rows = _load_active_memory_items(_W(_conn()), "t")
    assert [r["id"] for r in rows] == ["m6", "m5", "m4"]


def test_bad_env_falls_back(monkeypatch):
    monkeypatch.setenv("MEMORY_CURATION_ACTIVE_LIMIT", "zzz")
    assert len(_load_active_memory_items(_W(_conn()), "t")) == 7
