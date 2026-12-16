from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"
os.environ["A30_LOCKDOWN"] = "false"

from uuid import uuid4  # noqa: E402
from app.db import get_connection, init_db  # noqa: E402
from app.helpers import utc_now  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from app.services.memory_freshness import flag_memories, freshness_flag  # noqa: E402

def _insert(conn, tid, item_id, **kw):
    row = {"subject": "s", "memory_type": "semantic", "status": "active", "content": "some durable fact here", "sensitivity": "internal",
           "confidence": 0.9, "source": "test", "category": "fact", "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z"}
    row.update(kw)
    cols = ", ".join(["id", "tenant_id"] + list(row))
    marks = ", ".join("?" * (2 + len(row)))
    conn.execute(f"INSERT INTO memory_items ({cols}) VALUES ({marks})", [item_id, tid] + list(row.values()))


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db(os.environ["DATABASE_URL"])
        cls.conn = get_connection()
        cls.tid = cls.conn.execute("SELECT id FROM tenants LIMIT 1").fetchone()["id"]

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
        os.path.exists(TEST_DB_FILE.name) and os.remove(TEST_DB_FILE.name)
NOW = datetime(2026, 6, 1, tzinfo=timezone.utc)


class TestFreshness(Base):
    def test_thresholds(self):
        self.assertEqual(freshness_flag("task", "2026-05-25T00:00:00Z", now=NOW), "fresh")
        self.assertEqual(freshness_flag("task", "2026-05-01T00:00:00Z", now=NOW), "aging")
        self.assertEqual(freshness_flag("task", "2026-01-01T00:00:00Z", now=NOW), "stale")
        self.assertEqual(freshness_flag("fact", "garbage", now=NOW), "unknown")

    def test_flag_rows(self):
        f1, f2 = str(uuid4()), str(uuid4())  # memory_items.id is uuid on PG
        _insert(self.conn, self.tid, f1, category="preference", updated_at="2025-01-01T00:00:00Z")  # PG CHECK forbids "task"; same 516d->stale outcome via preference thresholds
        _insert(self.conn, self.tid, f2, category="fact", updated_at="2026-05-30T00:00:00Z")
        flags = {str(f["id"]): f["freshness"] for f in flag_memories(self.conn, tenant_id=self.tid, now=NOW)}
        self.assertEqual((flags[f1], flags[f2]), ("stale", "fresh"))


if __name__ == "__main__":
    unittest.main()
