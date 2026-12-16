from __future__ import annotations

import contextlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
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
from worker import main as worker_main  # noqa: E402


class _NoRedis:
    def push_dlq(self, **kw):
        self.dlq = kw
        return True


class _RenewBeforeUpdate:
    """Proxy: a live worker renews the lease between reclaim's SELECT and UPDATE."""

    def __init__(self, conn, task_id):
        self._c, self._id, self._done = conn, task_id, False

    def execute(self, sql, params=()):
        if not self._done and sql.lstrip().upper().startswith("UPDATE TASKS"):
            self._done = True
            self._c.execute("UPDATE tasks SET locked_by='live', lock_expires_at='2999-01-01T00:00:00Z' WHERE id = ?", (self._id,))
        return self._c.execute(sql, params)

    def __getattr__(self, name):
        return getattr(self._c, name)


class TestReclaimRace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db(os.environ["DATABASE_URL"])
        with db_session() as conn:
            row = conn.execute("SELECT tenant_id, id, owner_id FROM projects LIMIT 1").fetchone()
            cls.tenant_id, cls.project_id, cls.user_id = str(row["tenant_id"]), str(row["id"]), str(row["owner_id"])

    @classmethod
    def tearDownClass(cls):
        os.path.exists(TEST_DB_FILE.name) and os.remove(TEST_DB_FILE.name)

    def _task(self, attempts, max_attempts):
        tid = str(uuid4())
        with db_session() as conn:
            conn.execute(
                "INSERT INTO tasks (id, tenant_id, project_id, created_by, title, task_type, priority, status, input, operation_id, locked_by, lock_expires_at, attempt_count, max_attempts, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, 't', 'research', 2, 'running', '{}', ?, 'dead', '2020-01-01T00:00:00Z', ?, ?, '2026-11-23T00:00:00Z', '2026-11-23T00:00:00Z')",
                (tid, self.tenant_id, self.project_id, self.user_id, str(uuid4()), attempts, max_attempts),
            )
        return tid

    def _run_with_renewal(self, tid):
        real = worker_main.db_session

        @contextlib.contextmanager
        def wrapped(*a, **kw):
            with real(*a, **kw) as conn:
                yield _RenewBeforeUpdate(conn, tid)

        q = _NoRedis()
        with patch.object(worker_main, "db_session", wrapped):
            n = worker_main.reclaim_expired_locks(self.tenant_id, queue=q)
        with db_session() as conn:
            row = conn.execute("SELECT status, locked_by, attempt_count FROM tasks WHERE id = ?", (tid,)).fetchone()
        return n, row, q

    def test_renewed_lease_is_not_reclaimed_retry_path(self):
        tid = self._task(0, 3)
        n, row, _ = self._run_with_renewal(tid)
        self.assertEqual((row["status"], row["locked_by"], row["attempt_count"]), ("running", "live", 0))
        self.assertEqual(n, 0)

    def test_renewed_lease_is_not_failed_or_dlqd(self):
        tid = self._task(2, 3)
        n, row, q = self._run_with_renewal(tid)
        self.assertEqual((row["status"], row["locked_by"]), ("running", "live"))
        self.assertEqual(n, 0)
        self.assertFalse(hasattr(q, "dlq"))


if __name__ == "__main__":
    unittest.main()
