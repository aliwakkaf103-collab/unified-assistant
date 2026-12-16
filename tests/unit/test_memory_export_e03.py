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
from app.services.memory_export import export_memory  # noqa: E402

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

class TestExport(Base):
    def test_export_scopes_and_hides(self):
        x1 = str(uuid4())  # memory_items.id is uuid on PG
        _insert(self.conn, self.tid, x1, provenance='{"a": 1}')
        _insert(self.conn, self.tid, str(uuid4()), sensitivity="restricted")
        _insert(self.conn, self.tid, str(uuid4()), status="rejected")
        out = export_memory(self.conn, tenant_id=self.tid)
        ids = [str(i["id"]) for i in out["items"]]
        self.assertEqual(ids, [x1])
        self.assertEqual(out["withheld_sensitive"], 1)
        self.assertEqual(out["items"][0]["provenance"], {"a": 1})
        self.assertNotIn("embedding", out["items"][0])

    def test_include_sensitive_and_other_tenant_empty(self):
        out = export_memory(self.conn, tenant_id=self.tid, include_sensitive=True)
        self.assertEqual(export_memory(self.conn, tenant_id=str(uuid4()))["count"], 0)


if __name__ == "__main__":
    unittest.main()
