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
from app.helpers import get_idempotency_record, hash_payload, save_idempotency_record  # noqa: E402
from domain import AgentState, TaskStatus, validate_task_transition  # noqa: E402
from providers.tool_gateway import ProductionToolGateway  # noqa: E402
from worker.queue import compute_backoff_seconds  # noqa: E402

class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db(os.environ["DATABASE_URL"])
        cls.conn = get_connection()
        cls.tid = str(cls.conn.execute("SELECT id FROM tenants LIMIT 1").fetchone()["id"])

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
        os.path.exists(TEST_DB_FILE.name) and os.remove(TEST_DB_FILE.name)

class TestBackoff(unittest.TestCase):
    def test_grows_and_caps(self):
        vals = [compute_backoff_seconds(n) for n in range(1, 12)]
        self.assertTrue(all(v <= 120.0 + 1.0 for v in vals))
        self.assertLess(vals[0], vals[3])
        self.assertGreaterEqual(vals[-1], 120.0)

    def test_attempt_zero_and_negative_do_not_crash(self):
        self.assertGreater(compute_backoff_seconds(0), 0)
        self.assertGreater(compute_backoff_seconds(-5), 0)


class TestRetryStateMachine(unittest.TestCase):
    def test_retry_paths(self):
        self.assertTrue(validate_task_transition(TaskStatus.RUNNING, TaskStatus.RETRYING))
        self.assertTrue(validate_task_transition(TaskStatus.RETRYING, TaskStatus.RUNNING))
        self.assertTrue(validate_task_transition(TaskStatus.FAILED, TaskStatus.QUEUED))

    def test_terminal_states_stay_terminal(self):
        for terminal in (TaskStatus.COMPLETED, TaskStatus.CANCELLED, TaskStatus.EXPIRED):
            for target in TaskStatus:
                self.assertFalse(validate_task_transition(terminal, target), (terminal, target))


class TestIdempotency(Base):
    def test_same_key_returns_saved_response_and_second_insert_is_rejected(self):
        h = hash_payload({"a": 1})
        save_idempotency_record(self.conn, tenant_id=self.tid, idempotency_key="k1", method="POST", path="/x", request_hash=h, response_status=201, response_body={"ok": True})
        rec = get_idempotency_record(self.conn, tenant_id=self.tid, idempotency_key="k1")
        self.assertEqual(rec["request_hash"], h)
        with self.assertRaises(Exception):
            save_idempotency_record(self.conn, tenant_id=self.tid, idempotency_key="k1", method="POST", path="/x", request_hash=h, response_status=201, response_body={})

    def test_keys_are_tenant_scoped(self):
        self.assertIsNone(get_idempotency_record(self.conn, tenant_id=str(uuid4()), idempotency_key="k1"))

    def test_hash_is_order_independent(self):
        self.assertEqual(hash_payload({"a": 1, "b": 2}), hash_payload({"b": 2, "a": 1}))


class TestGatewayRetrySafety(unittest.TestCase):
    def test_rate_limit_blocks_retry_storm(self):
        gw = ProductionToolGateway()
        results = [gw.execute("calculator", {"expression": "1+1"}, tenant_id="t", allowed_tools={"calculator"}) for _ in range(35)]
        self.assertEqual(sum(1 for r in results if r.ok), 30)
        self.assertEqual(results[-1].error, "Tool rate limit exceeded")

    def test_side_effect_tool_never_runs_without_approval_even_on_retry(self):
        gw = ProductionToolGateway()
        for _ in range(3):
            r = gw.execute("external_notify", {"recipient": "a@b.c", "message": "hi"}, tenant_id="t", allowed_tools={"external_notify"})
            self.assertFalse(r.ok)
            self.assertTrue(r.requires_approval)


if __name__ == "__main__":
    unittest.main()
