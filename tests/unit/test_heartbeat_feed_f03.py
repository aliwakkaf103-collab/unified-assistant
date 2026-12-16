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
from worker.heartbeat_feed import build_heartbeat_feed  # noqa: E402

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
            (cls.pid, cls.tid, cls.uid, "hb", "HB"))
        cls.did = str(uuid4())
        cls.conn.execute(
            "INSERT INTO agent_definitions (id, tenant_id, project_id, key, name, created_by, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')",
            (cls.did, cls.tid, cls.pid, "hb", "HB", cls.uid))

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
        os.path.exists(TEST_DB_FILE.name) and os.remove(TEST_DB_FILE.name)

def _agent(conn, tid, pid, did, state, hb):
    aid = str(uuid4())  # agent_instances.id is uuid on PG
    conn.execute(
        "INSERT INTO agent_instances (id, tenant_id, project_id, definition_id, definition_version, state, last_heartbeat_at, operation_id, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, 1, ?, ?, ?, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')", (aid, tid, pid, did, state, hb, str(uuid4())))
    return aid


class TestFeed(Base):
    def test_classification(self):
        now = datetime(2026, 6, 1, 12, 0, 0, tzinfo=timezone.utc)
        a1 = _agent(self.conn, self.tid, self.pid, self.did, "running", "2026-06-01T11:59:30Z")
        a2 = _agent(self.conn, self.tid, self.pid, self.did, "running", "2026-06-01T11:50:00Z")
        a3 = _agent(self.conn, self.tid, self.pid, self.did, "running", None)
        a4 = _agent(self.conn, self.tid, self.pid, self.did, "stopped", "2026-01-01T00:00:00Z")
        out = build_heartbeat_feed(self.conn, tenant_id=self.tid, now=now)
        by = {str(a["id"]): a["status"] for a in out["agents"]}  # uuid objects on PG
        self.assertEqual(by, {a1: "healthy", a2: "stale", a3: "never", a4: "idle"})
        self.assertEqual(out["summary"], {"healthy": 1, "stale": 1, "never": 1, "idle": 1})

    def test_tenant_scope(self):
        self.assertEqual(build_heartbeat_feed(self.conn, tenant_id=str(uuid4()))["agents"], [])


if __name__ == "__main__":
    unittest.main()
