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
from app.services.memory_dedupe import find_duplicate_groups, merge_duplicates  # noqa: E402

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

class TestDedupe(Base):
    def test_merge_keeps_oldest(self):
        d1, d2, d3 = str(uuid4()), str(uuid4()), str(uuid4())  # memory_items.id is uuid on PG
        _insert(self.conn, self.tid, d1, content="Ali likes tea!", created_at="2026-01-01T00:00:00Z")
        _insert(self.conn, self.tid, d2, content="ali  likes tea", created_at="2026-02-01T00:00:00Z")
        _insert(self.conn, self.tid, d3, content="Something else entirely")
        groups = [[str(i) for i in g] for g in find_duplicate_groups(self.conn, tenant_id=self.tid)]
        self.assertEqual(groups, [[d1, d2]])
        out = merge_duplicates(self.conn, tenant_id=self.tid)
        self.assertTrue(out["dry_run"])
        self.assertEqual(self.conn.execute("SELECT status FROM memory_items WHERE id = ?", (d2,)).fetchone()["status"], "active")
        out = merge_duplicates(self.conn, tenant_id=self.tid, dry_run=False)
        self.assertEqual(out["merged"], 1)
        row = self.conn.execute("SELECT status, supersedes_id FROM memory_items WHERE id = ?", (d2,)).fetchone()
        self.assertEqual((row["status"], str(row["supersedes_id"])), ("superseded", d1))
        self.assertEqual(self.conn.execute("SELECT status FROM memory_items WHERE id = ?", (d1,)).fetchone()["status"], "active")

    def test_tenant_scoped(self):
        self.assertEqual(find_duplicate_groups(self.conn, tenant_id=str(uuid4())), [])


if __name__ == "__main__":
    unittest.main()
