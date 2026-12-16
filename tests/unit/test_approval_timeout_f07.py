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
from worker.approval_timeout import expire_pending_approvals  # noqa: E402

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
            (cls.pid, cls.tid, cls.uid, "f07", "F07"))

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
        os.path.exists(TEST_DB_FILE.name) and os.remove(TEST_DB_FILE.name)

def _task(conn, tid, pid, uid, status):
    task_id = str(uuid4())  # tasks.id is uuid on PG
    conn.execute(
        "INSERT INTO tasks (id, tenant_id, project_id, created_by, title, status, operation_id, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, 't', ?, ?, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')", (task_id, tid, pid, uid, status, str(uuid4())))
    return task_id


def _appr(conn, tid, pid, task_id, status, expires):
    aid = str(uuid4())  # approval_requests.id is uuid on PG
    conn.execute(
        "INSERT INTO approval_requests (id, tenant_id, project_id, task_id, action_type, risk_level, payload_hash, status, expires_at, created_at)"
        " VALUES (?, ?, ?, ?, 'external_notify', 'high', 'h', ?, ?, '2026-01-01T00:00:00Z')", (aid, tid, pid, task_id, status, expires))
    return aid


class TestApprovalTimeout(Base):
    def test_expiry(self):
        t1 = _task(self.conn, self.tid, self.pid, self.uid, "awaiting_approval")
        t2 = _task(self.conn, self.tid, self.pid, self.uid, "awaiting_approval")
        t3 = _task(self.conn, self.tid, self.pid, self.uid, "completed")
        a1 = _appr(self.conn, self.tid, self.pid, t1, "pending", "2020-01-01T00:00:00Z")
        a2 = _appr(self.conn, self.tid, self.pid, t2, "pending", "2999-01-01T00:00:00Z")
        a3 = _appr(self.conn, self.tid, self.pid, t3, "pending", "2020-01-01T00:00:00Z")
        a4 = _appr(self.conn, self.tid, self.pid, None, "approved", "2020-01-01T00:00:00Z")
        out = expire_pending_approvals(self.conn, tenant_id=self.tid)
        self.assertEqual(sorted(str(i) for i in out["expired_approvals"]), sorted([a1, a3]))  # uuid objects on PG
        self.assertEqual([str(i) for i in out["expired_tasks"]], [t1])  # completed task stays completed (illegal transition)
        q = lambda tbl, i: self.conn.execute(f"SELECT status FROM {tbl} WHERE id=?", (i,)).fetchone()["status"]
        self.assertEqual((q("approval_requests", a2), q("approval_requests", a4)), ("pending", "approved"))
        self.assertEqual((q("tasks", t1), q("tasks", t2), q("tasks", t3)), ("expired", "awaiting_approval", "completed"))

    def test_second_run_is_noop_and_scoped(self):
        self.assertEqual(expire_pending_approvals(self.conn, tenant_id=str(uuid4())), {"expired_approvals": [], "expired_tasks": []})


if __name__ == "__main__":
    unittest.main()
