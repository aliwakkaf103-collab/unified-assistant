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
from worker.cost_attribution import attribute_costs  # noqa: E402

class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db(os.environ["DATABASE_URL"])
        cls.conn = get_connection()
        if cls.conn.dialect == "sqlite":
            cls.conn.execute("PRAGMA foreign_keys = OFF")
        cls.tid = cls.conn.execute("SELECT id FROM tenants LIMIT 1").fetchone()["id"]
        # Real FK parents: PG enforces references (no PRAGMA off there).
        cls.uid = cls.conn.execute("SELECT id FROM users LIMIT 1").fetchone()["id"]
        cls.pid = str(uuid4())
        cls.conn.execute(
            "INSERT INTO projects (id, tenant_id, owner_id, key, name, created_at, updated_at) VALUES (?, ?, ?, ?, ?, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')",
            (cls.pid, cls.tid, cls.uid, "f09", "F09"))
        cls.t1, cls.t2 = str(uuid4()), str(uuid4())
        for t in (cls.t1, cls.t2):
            cls.conn.execute(
                "INSERT INTO tasks (id, tenant_id, project_id, created_by, title, status, operation_id, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, 't', 'completed', ?, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')", (t, cls.tid, cls.pid, cls.uid, str(uuid4())))

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
        os.path.exists(TEST_DB_FILE.name) and os.remove(TEST_DB_FILE.name)

def _u(conn, tid, uid, agent, cost, task=None, actual=1, ts="2026-06-01T00:00:00Z"):
    conn.execute(
        "INSERT INTO usage_records (id, tenant_id, task_id, agent_key, provider, model, tokens_in, tokens_out, cost_usd, is_actual, created_at)"
        " VALUES (?, ?, ?, ?, 'p', 'm', 10, 5, ?, ?, ?)", (str(uuid4()), tid, task, agent, cost, bool(actual), ts))  # id/is_actual are uuid/bool on PG


class TestCosts(Base):
    def test_grouping_and_share(self):
        _u(self.conn, self.tid, None, "research", 0.3, self.t1)
        _u(self.conn, self.tid, None, "research", 0.1, self.t1, actual=0)
        _u(self.conn, self.tid, None, "coding", 0.6, self.t2)
        out = attribute_costs(self.conn, tenant_id=self.tid)
        self.assertEqual(out["total_usd"], 1.0)
        self.assertEqual([a["agent_key"] for a in out["agents"]], ["coding", "research"])
        self.assertEqual(out["agents"][0]["share_pct"], 60.0)
        self.assertEqual(out["agents"][1]["estimated_calls"], 1)
        self.assertEqual(out["top_tasks"][0], {"task_id": self.t2, "cost_usd": 0.6})

    def test_since_and_scope(self):
        _u(self.conn, self.tid, None, "old", 5.0, ts="2020-01-01T00:00:00Z")
        out = attribute_costs(self.conn, tenant_id=self.tid, since="2026-01-01T00:00:00Z")
        self.assertNotIn("old", [a["agent_key"] for a in out["agents"]])
        self.assertEqual(attribute_costs(self.conn, tenant_id=str(uuid4()))["total_usd"], 0.0)


if __name__ == "__main__":
    unittest.main()
