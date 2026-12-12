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
from app.services.memory_correction import MemoryCorrectionError, correct_memory  # noqa: E402


def _insert(conn, tenant_id, item_id, status="active", subject="city", content="Ali lives in Homs"):
    conn.execute(
        "INSERT INTO memory_items (id, tenant_id, subject, memory_type, status, content, source, category, created_at, updated_at)"
        " VALUES (?, ?, ?, 'semantic', ?, ?, 'test', 'fact', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')",
        (item_id, tenant_id, subject, status, content),
    )


class TestMemoryCorrection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db(os.environ["DATABASE_URL"])
        cls.conn = get_connection()
        cls.tid = cls.conn.execute("SELECT id FROM tenants LIMIT 1").fetchone()["id"]
        cls.uid = cls.conn.execute("SELECT id FROM users LIMIT 1").fetchone()["id"]  # reviewed_by FK on PG

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
        os.path.exists(TEST_DB_FILE.name) and os.remove(TEST_DB_FILE.name)

    def test_correction_supersedes_old_and_links(self):
        m1 = str(uuid4())  # memory_items.id is uuid on PG
        _insert(self.conn, self.tid, m1)
        out = correct_memory(self.conn, tenant_id=self.tid, item_id=m1, new_content="Ali lives in Damascus", corrected_by=str(self.uid), reason="moved")
        old = self.conn.execute("SELECT status FROM memory_items WHERE id = ?", (m1,)).fetchone()
        new = self.conn.execute("SELECT * FROM memory_items WHERE id = ?", (out["id"],)).fetchone()
        self.assertEqual(old["status"], "superseded")
        self.assertEqual(new["status"], "active")
        self.assertEqual(str(new["supersedes_id"]), m1)  # uuid object on PG
        self.assertIn("correction", new["provenance"])

    def test_other_tenant_cannot_correct(self):
        m2 = str(uuid4())
        _insert(self.conn, self.tid, m2)
        with self.assertRaises(MemoryCorrectionError):
            correct_memory(self.conn, tenant_id=str(uuid4()), item_id=m2, new_content="x y z", corrected_by=str(self.uid))
        self.assertEqual(self.conn.execute("SELECT status FROM memory_items WHERE id = ?", (m2,)).fetchone()["status"], "active")

    def test_rejects_empty_and_non_correctable(self):
        m3, m4 = str(uuid4()), str(uuid4())
        _insert(self.conn, self.tid, m3, status="rejected")
        with self.assertRaises(MemoryCorrectionError):
            correct_memory(self.conn, tenant_id=self.tid, item_id=m3, new_content="new", corrected_by=str(self.uid))
        _insert(self.conn, self.tid, m4)
        with self.assertRaises(MemoryCorrectionError):
            correct_memory(self.conn, tenant_id=self.tid, item_id=m4, new_content="   ", corrected_by=str(self.uid))


if __name__ == "__main__":
    unittest.main()
