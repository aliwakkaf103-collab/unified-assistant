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

from app.db import get_connection, init_db  # noqa: E402
from app.helpers import utc_now  # noqa: E402
from uuid import uuid4  # noqa: E402
from app.helpers import record_audit_event  # noqa: E402
from worker.run_timeline import build_run_timeline  # noqa: E402

class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db(os.environ["DATABASE_URL"])
        cls.conn = get_connection()
        cls.tid = str(cls.conn.execute("SELECT id FROM tenants LIMIT 1").fetchone()["id"])
        cls.uid = str(cls.conn.execute("SELECT id FROM users LIMIT 1").fetchone()["id"])
        cls.pid = str(uuid4())
        cls.conn.execute(
            "INSERT INTO projects (id, tenant_id, owner_id, key, name, description, status, created_at, updated_at)"
            " VALUES (?, ?, ?, 'proj', 'Project', '', 'active', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')",
            (cls.pid, cls.tid, cls.uid),
        )

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
        os.path.exists(TEST_DB_FILE.name) and os.remove(TEST_DB_FILE.name)

class TestTimeline(Base):
    def test_ordering_and_content(self):
        task_id = str(uuid4())
        self.conn.execute(
            "INSERT INTO tasks (id, tenant_id, project_id, created_by, title, status, attempt_count, operation_id, started_at, completed_at, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, 'Summarise', 'completed', 1, ?, '2026-06-01T10:00:05Z', '2026-06-01T10:01:00Z', '2026-06-01T10:00:00Z', '2026-06-01T10:01:00Z')",
            (task_id, self.tid, self.pid, self.uid, str(uuid4())))
        self.conn.execute(
            "INSERT INTO approval_requests (id, tenant_id, project_id, task_id, action_type, risk_level, payload_hash, status, decided_at, expires_at, created_at)"
            " VALUES (?, ?, ?, ?, 'external_notify', 'high', 'h', 'approved', '2026-06-01T10:00:40Z', '2999-01-01T00:00:00Z', '2026-06-01T10:00:20Z')",
            (str(uuid4()), self.tid, self.pid, task_id))
        record_audit_event(self.conn, tenant_id=self.tid, actor_type="agent", actor_id=None, action="task.step", resource_type="task", resource_id=task_id, outcome="success")
        out = build_run_timeline(self.conn, tenant_id=self.tid, task_id=task_id)
        labels = [e["label"] for e in out["events"] if e["kind"] != "audit"]
        self.assertEqual(labels, ["created", "started", "approval requested: external_notify", "approval approved", "completed"])
        self.assertEqual(out["events"][0]["label"], "created")
        self.assertTrue(any(e["kind"] == "audit" and e["label"] == "task.step" for e in out["events"]))
        ats = [str(e["at"]) for e in out["events"]]
        self.assertEqual(ats, sorted(ats))

    def test_unknown_or_foreign_task(self):
        self.assertIsNone(build_run_timeline(self.conn, tenant_id=self.tid, task_id=str(uuid4())))
        self.assertIsNone(build_run_timeline(self.conn, tenant_id=str(uuid4()), task_id=str(uuid4())))


if __name__ == "__main__":
    unittest.main()
