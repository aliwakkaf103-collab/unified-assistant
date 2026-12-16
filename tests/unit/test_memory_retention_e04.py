from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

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

from app.db import get_connection, init_db  # noqa: E402
from app.helpers import utc_now  # noqa: E402
from app.services.memory_retention import run_retention  # noqa: E402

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

class TestRetention(Base):
    def test_dry_run_then_apply(self):
        r1, r2, r3, r4 = (str(uuid4()) for _ in range(4))
        _insert(self.conn, self.tid, r1, expires_at="2020-01-01T00:00:00Z")
        _insert(self.conn, self.tid, r2, expires_at="2999-01-01T00:00:00Z")
        _insert(self.conn, self.tid, r3, status="candidate", created_at="2020-01-01T00:00:00Z")
        _insert(self.conn, self.tid, r4, status="candidate", created_at=utc_now())
        out = run_retention(self.conn, tenant_id=self.tid)
        self.assertTrue(out["dry_run"])
        self.assertEqual([str(i) for i in out["expired"]], [r1])
        self.assertEqual([str(i) for i in out["stale_candidates"]], [r3])
        self.assertEqual(self.conn.execute("SELECT status FROM memory_items WHERE id=?", (r1,)).fetchone()["status"], "active")
        run_retention(self.conn, tenant_id=self.tid, dry_run=False)
        st = lambda i: self.conn.execute("SELECT status FROM memory_items WHERE id=?", (i,)).fetchone()["status"]
        self.assertEqual((st(r1), st(r2), st(r3), st(r4)), ("superseded", "active", "rejected", "candidate"))

    def test_other_tenant_untouched(self):
        r5 = str(uuid4())
        _insert(self.conn, self.tid, r5, expires_at="2020-01-01T00:00:00Z")
        run_retention(self.conn, tenant_id=str(uuid4()), dry_run=False)  # a tenant that does not exist
        self.assertEqual(self.conn.execute("SELECT status FROM memory_items WHERE id=?", (r5,)).fetchone()["status"], "active")


if __name__ == "__main__":
    unittest.main()
