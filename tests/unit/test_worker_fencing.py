"""Worker fencing: a stale worker whose lease was reclaimed cannot write
terminal task state. Ported from the arena spine's fenced finish() - terminal
UPDATEs now carry AND locked_by = <this worker>, and a discarded write is
audited as task.completion_discarded with no DLQ push and no notification."""
from __future__ import annotations

import json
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

from app.db import db_session, init_db  # noqa: E402
from app.helpers import utc_now  # noqa: E402
from worker.main import _handle_task_failure  # noqa: E402


class _NoRedis:
    def __init__(self) -> None:
        self.dlq: dict | None = None

    def push_dlq(self, **kw):
        self.dlq = kw
        return True


class TestWorkerFencing(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.tenant_id = "t-fencing"
        with db_session(tenant_id=cls.tenant_id) as conn:
            now = utc_now()
            conn.execute(
                "INSERT INTO tenants (id, slug, name, plan, status, created_at, updated_at) VALUES (?, 'fencing-ws', 'Fencing', 'standard', 'active', ?, ?)",
                (cls.tenant_id, now, now),
            )
            conn.execute(
                "INSERT INTO users (id, email, password_hash, display_name, status, created_at, updated_at) VALUES ('u-fencing', 'fencing@example.test', 'x', 'f', 'active', ?, ?)",
                (now, now),
            )
            conn.execute(
                "INSERT INTO projects (id, tenant_id, owner_id, key, name, status, created_at, updated_at) VALUES ('p-fencing', ?, 'u-fencing', 'fencing', 'Fencing', 'active', ?, ?)",
                (cls.tenant_id, now, now),
            )

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _task(self, *, locked_by: str | None, attempt_count: int = 0, max_attempts: int = 3) -> str:
        tid = str(uuid4())
        now = utc_now()
        with db_session(tenant_id=self.tenant_id) as conn:
            conn.execute(
                """
                INSERT INTO tasks (id, tenant_id, project_id, created_by, title, task_type, priority, status, input, plan_json,
                                   operation_id, attempt_count, max_attempts, locked_by, created_at, updated_at)
                VALUES (?, ?, 'p-fencing', 'u-fencing', 'fencing task', 'research', 2, 'running', '{}', '{}', ?, ?, ?, ?, ?, ?)
                """,
                (tid, self.tenant_id, str(uuid4()), attempt_count, max_attempts, locked_by, now, now),
            )
        return tid

    def _row(self, tid: str) -> dict:
        with db_session(tenant_id=self.tenant_id) as conn:
            return dict(conn.execute("SELECT * FROM tasks WHERE id = ?", (tid,)).fetchone())

    def _discard_audit(self, tid: str) -> list[dict]:
        with db_session(tenant_id=self.tenant_id) as conn:
            return [dict(r) for r in conn.execute(
                "SELECT * FROM audit_events WHERE resource_type = 'task' AND resource_id = ? AND action = 'task.completion_discarded'",
                (tid,),
            ).fetchall()]

    def test_stale_worker_terminal_write_discarded(self) -> None:
        # worker-a claimed, lease expired, worker-b reclaimed: a's write must not land
        tid = self._task(locked_by="worker-b")
        q = _NoRedis()
        with db_session(tenant_id=self.tenant_id) as conn:
            applied = _handle_task_failure(
                conn, q, tenant_id=self.tenant_id,
                task=self._row(tid), plan={}, error="boom", step_results=[], worker_id="worker-a",
            )
        self.assertFalse(applied)
        row = self._row(tid)
        self.assertEqual(row["status"], "running")  # untouched
        self.assertEqual(row["locked_by"], "worker-b")
        self.assertIsNone(q.dlq)  # no DLQ push from the stale worker
        audits = self._discard_audit(tid)
        self.assertEqual(len(audits), 1)
        self.assertEqual(audits[0]["outcome"], "denied")

    def test_stale_worker_dlq_path_discarded(self) -> None:
        tid = self._task(locked_by="worker-b", attempt_count=2, max_attempts=3)
        # bump to final attempt
        with db_session(tenant_id=self.tenant_id) as conn:
            conn.execute("UPDATE tasks SET attempt_count = 2 WHERE id = ?", (tid,))
        q = _NoRedis()
        with db_session(tenant_id=self.tenant_id) as conn:
            applied = _handle_task_failure(
                conn, q, tenant_id=self.tenant_id,
                task=self._row(tid), plan={}, error="boom", step_results=[], worker_id="worker-a",
            )
        self.assertFalse(applied)
        self.assertEqual(self._row(tid)["status"], "running")
        self.assertIsNone(q.dlq)

    def test_owning_worker_write_applies(self) -> None:
        tid = self._task(locked_by="worker-a")
        q = _NoRedis()
        with db_session(tenant_id=self.tenant_id) as conn:
            applied = _handle_task_failure(
                conn, q, tenant_id=self.tenant_id,
                task=self._row(tid), plan={}, error="boom", step_results=[], worker_id="worker-a",
            )
        self.assertTrue(applied)
        row = self._row(tid)
        self.assertEqual(row["status"], "retrying")
        self.assertIsNone(row["locked_by"])
        self.assertEqual(self._discard_audit(tid), [])


if __name__ == "__main__":
    unittest.main()
