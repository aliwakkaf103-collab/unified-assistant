from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"

from app.db import init_db  # noqa: E402
from worker import main as worker_main  # noqa: E402


class _Q:
    def is_available(self):
        return False

    def enqueue_task(self, **kw):
        return True


class TestTenantIsolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db(os.environ["DATABASE_URL"])

    @classmethod
    def tearDownClass(cls):
        os.path.exists(TEST_DB_FILE.name) and os.remove(TEST_DB_FILE.name)

    def test_process_pending_tasks_continues_after_tenant_failure(self):
        seen = []

        def fake_reclaim(tenant_id, queue=None):
            seen.append(tenant_id)
            if tenant_id == "bad":
                raise RuntimeError("poison tenant")
            return 0

        with patch.object(worker_main, "_active_tenant_ids", return_value=["bad", "good"]), patch.object(
            worker_main, "reclaim_expired_locks", side_effect=fake_reclaim
        ):
            self.assertEqual(worker_main.process_pending_tasks(queue=_Q(), tool_gateway=object(), model_provider=object()), 0)
        self.assertEqual(seen, ["bad", "good"])

    def test_outbox_and_heartbeat_checks_continue_after_tenant_failure(self):
        calls = []
        real = worker_main.db_session

        def flaky(*a, **kw):
            calls.append(kw.get("tenant_id"))
            if kw.get("tenant_id") == "bad":
                raise RuntimeError("db error")
            return real(*a, **kw)

        with patch.object(worker_main, "_active_tenant_ids", return_value=["bad", "good"]), patch.object(worker_main, "db_session", side_effect=flaky):
            worker_main.dispatch_outbox_events(queue=_Q())
            worker_main.check_stale_agent_heartbeats()
        self.assertEqual(calls.count("good"), 2)


if __name__ == "__main__":
    unittest.main()
