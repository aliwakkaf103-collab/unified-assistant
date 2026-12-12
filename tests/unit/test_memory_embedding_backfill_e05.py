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
from app.services.memory_embedding_backfill import backfill_embeddings  # noqa: E402
from providers.embeddings import DeterministicDevEmbeddingProvider  # noqa: E402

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

class _Boom:
    def embed_text(self, text):
        raise RuntimeError("down")


class TestBackfill(Base):
    def test_fills_missing_only(self):
        b1, b2 = str(uuid4()), str(uuid4())  # memory_items.id is uuid on PG
        vec = "[" + ",".join(["0.1"] * 1536) + "]"  # embedding is vector(1536) on PG
        _insert(self.conn, self.tid, b1)
        _insert(self.conn, self.tid, b2, embedding=vec)
        out = backfill_embeddings(self.conn, tenant_id=self.tid, provider=DeterministicDevEmbeddingProvider())
        self.assertEqual(out["embedded"], 1)
        self.assertTrue(self.conn.execute("SELECT embedding FROM memory_items WHERE id = ?", (b1,)).fetchone()["embedding"])
        kept = str(self.conn.execute("SELECT embedding FROM memory_items WHERE id = ?", (b2,)).fetchone()["embedding"])
        self.assertEqual(kept, vec)

    def test_provider_failure_is_reported_not_raised(self):
        b3 = str(uuid4())
        _insert(self.conn, self.tid, b3)
        out = backfill_embeddings(self.conn, tenant_id=self.tid, provider=_Boom())
        self.assertEqual(out["embedded"], 0)
        self.assertEqual(str(out["failed"][0]["id"]), b3)


if __name__ == "__main__":
    unittest.main()
