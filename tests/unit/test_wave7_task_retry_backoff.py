"""S32: task retry with capped exponential backoff + max attempts.

Verifies the existing worker implementation: compute_backoff_seconds grows
exponentially and caps at 120s (plus bounded jitter), and
reclaim_expired_locks moves a stale-locked task to 'retrying' with a future
next_retry_at while attempts remain, or to 'failed' with a DLQ push at max.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["DATABASE_URL"] = _TEST_DB_URL

from app.db import db_session, init_db  # noqa: E402
from app.helpers import utc_now  # noqa: E402
from worker.main import reclaim_expired_locks  # noqa: E402
from worker.queue import compute_backoff_seconds  # noqa: E402


class FakeQueue:
    def __init__(self) -> None:
        self.dlq: list[dict] = []

    def push_dlq(self, *, tenant_id, task_id, reason, payload=None) -> bool:
        self.dlq.append({"tenant_id": tenant_id, "task_id": task_id, "reason": reason})
        return True


class TestBackoffCurve(unittest.TestCase):
    def test_exponential_growth_then_cap(self) -> None:
        # Jitter is at most min(1.0, 25% of the exponent term) above the base.
        self.assertLessEqual(compute_backoff_seconds(1), 2.0 + 0.5 + 0.001)
        self.assertGreaterEqual(compute_backoff_seconds(2), 4.0)
        self.assertGreaterEqual(compute_backoff_seconds(3), 8.0)
        for attempt in (10, 50, 5000):
            v = compute_backoff_seconds(attempt)
            self.assertLessEqual(v, 121.0, f"attempt {attempt}: {v} exceeds cap + max jitter")
            self.assertGreaterEqual(v, 120.0)

    def test_jitter_never_negative(self) -> None:
        for attempt in range(1, 8):
            base = 2.0 * (2 ** (attempt - 1))
            self.assertGreaterEqual(compute_backoff_seconds(attempt), min(base, 120.0))


class TestReclaimExpiredLocks(unittest.TestCase):
    DB = _TEST_DB_URL

    @classmethod
    def setUpClass(cls) -> None:
        init_db(cls.DB)

    def _seed_task(self, *, attempt_count: int, max_attempts: int) -> tuple[str, str]:
        tenant_id, task_id, project_id, user_id = (str(uuid4()) for _ in range(4))
        with db_session(self.DB) as conn:
            conn.execute("INSERT INTO tenants (id, slug, name, plan, status, created_at, updated_at) VALUES (?, ?, ?, 'standard', 'active', ?, ?)", (tenant_id, f"t-{tenant_id[:8]}", "T", utc_now(), utc_now()))
            conn.execute("INSERT INTO users (id, email, display_name, password_hash, token_version, mfa_enabled, status, invited, access_tier, created_at, updated_at) VALUES (?, ?, ?, 'x', 0, FALSE, 'active', FALSE, 'chat_user', ?, ?)", (user_id, f"u-{user_id[:8]}@t.test", "U", utc_now(), utc_now()))
            conn.execute("INSERT INTO projects (id, tenant_id, owner_id, key, name, description, status, created_at, updated_at) VALUES (?, ?, ?, 'main', 'P', '', 'active', ?, ?)", (project_id, tenant_id, user_id, utc_now(), utc_now()))
            conn.execute(
                """INSERT INTO tasks (id, tenant_id, project_id, created_by, title, task_type, priority, status, input, plan_json,
                    attempt_count, max_attempts, operation_id, locked_by, locked_at, lock_expires_at, created_at, updated_at)
                   VALUES (?, ?, ?, ?, 't', 'general', 3, 'running', '{}', '{}', ?, ?, ?, 'worker-1', '2020-01-01T00:00:00Z', '2020-01-01T00:01:00Z', ?, ?)""",
                (task_id, tenant_id, project_id, user_id, attempt_count, max_attempts, str(uuid4()), utc_now(), utc_now()),
            )
        return tenant_id, task_id

    def test_attempts_remaining_goes_retrying_with_future_retry_at(self) -> None:
        tenant_id, task_id = self._seed_task(attempt_count=1, max_attempts=3)
        q = FakeQueue()
        reclaimed = reclaim_expired_locks(tenant_id, queue=q)
        self.assertEqual(reclaimed, 1)
        with db_session(self.DB) as conn:
            row = conn.execute("SELECT status, attempt_count, next_retry_at, locked_by FROM tasks WHERE id = ?", (task_id,)).fetchone()
        self.assertEqual(row["status"], "retrying")
        self.assertEqual(int(row["attempt_count"]), 2)
        nra = row["next_retry_at"]
        if isinstance(nra, str):  # SQLite returns text; PG returns datetime
            nra = datetime.fromisoformat(nra.replace("Z", "+00:00"))
        self.assertGreater(nra, datetime.now(timezone.utc))
        self.assertIsNone(row["locked_by"])
        self.assertEqual(q.dlq, [])

    def test_max_attempts_goes_failed_and_dlq(self) -> None:
        tenant_id, task_id = self._seed_task(attempt_count=2, max_attempts=3)
        q = FakeQueue()
        reclaimed = reclaim_expired_locks(tenant_id, queue=q)
        self.assertEqual(reclaimed, 1)
        with db_session(self.DB) as conn:
            row = conn.execute("SELECT status, attempt_count, error_detail FROM tasks WHERE id = ?", (task_id,)).fetchone()
        self.assertEqual(row["status"], "failed")
        self.assertEqual(int(row["attempt_count"]), 3)
        detail = row["error_detail"]
        detail = json.loads(detail) if isinstance(detail, str) else detail  # jsonb: PG returns dict, SQLite str
        self.assertEqual(detail["reason"], "max_attempts_exceeded_after_lock_expiry")
        self.assertEqual(len(q.dlq), 1)
        self.assertEqual(q.dlq[0]["task_id"], task_id)


if __name__ == "__main__":
    unittest.main()
