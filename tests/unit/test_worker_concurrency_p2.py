from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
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
from app.helpers import enqueue_outbox_event  # noqa: E402
from providers import ToolGateway, ToolResult  # noqa: E402
from worker.main import _claim_task_ids, dispatch_outbox_events, process_pending_tasks, reclaim_expired_locks, run_forever  # noqa: E402
from worker.queue import RedisTaskQueue  # noqa: E402


class _FakeRedis:
    def __init__(self, *, alive: bool = True) -> None:
        self.alive = alive
        self.kv: dict[str, str] = {}
        self.zsets: dict[str, dict[str, float]] = {}
        self.sets: dict[str, set[str]] = {}
        self.lists: dict[str, list[str]] = {}
        self.streams: dict[str, list[dict[str, str]]] = {}

    def ping(self) -> bool:
        if not self.alive:
            raise ConnectionError("redis down")
        return True

    def set(self, k: str, v: str, nx: bool = False, ex: int | None = None) -> bool:
        if nx and k in self.kv:
            return False
        self.kv[k] = v
        return True

    def zadd(self, k: str, mapping: dict[str, float]) -> None:
        self.zsets.setdefault(k, {}).update(mapping)

    def sadd(self, k: str, v: str) -> None:
        self.sets.setdefault(k, set()).add(v)

    def zpopmin(self, k: str, count: int = 1):
        z = self.zsets.get(k, {})
        if not z:
            return []
        min_item = min(z.items(), key=lambda x: x[1])
        del z[min_item[0]]
        return [min_item]

    def delete(self, k: str) -> None:
        self.kv.pop(k, None)

    def rpush(self, k: str, v: str) -> None:
        self.lists.setdefault(k, []).append(v)

    def xadd(self, k: str, fields: dict[str, str], **kwargs) -> str:
        if not self.alive:
            raise ConnectionError("redis down")
        self.streams.setdefault(k, []).append(fields)
        return f"{len(self.streams[k])}-0"


class TestWorkerConcurrencyAndResilienceP2(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        with db_session() as conn:
            row = conn.execute("SELECT tenant_id, id, owner_id FROM projects LIMIT 1").fetchone()
            cls.tenant_id = str(row["tenant_id"])
            cls.project_id = str(row["id"])
            cls.user_id = str(row["owner_id"])

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _insert_task(self, *, title: str, status: str = "pending", deadline_at: str | None = None, plan_json: dict | None = None) -> str:
        tid = str(uuid4())
        with db_session() as conn:
            conn.execute(
                """
                INSERT INTO tasks (id, tenant_id, project_id, created_by, title, task_type, priority, status, input, plan_json, operation_id, deadline_at, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 'research', 2, ?, '{"risk_level":"low","autonomy_level":2}', ?, ?, ?, '2026-11-23T00:00:00Z', '2026-11-23T00:00:00Z')
                """,
                (tid, self.tenant_id, self.project_id, self.user_id, title, status, json.dumps(plan_json or {}), str(uuid4()), deadline_at),
            )
        return tid

    def test_01_atomic_claim_prevents_parallel_duplicate_execution(self) -> None:
        tid = self._insert_task(title="Concurrent task")
        with db_session() as conn:
            c1 = _claim_task_ids(conn, self.tenant_id, "worker-A")
            c2 = _claim_task_ids(conn, self.tenant_id, "worker-B")
        claimed_a = [str(r["id"]) for r in c1]
        claimed_b = [str(r["id"]) for r in c2]
        self.assertIn(tid, claimed_a)
        self.assertNotIn(tid, claimed_b)

        # Clean up lock
        with db_session() as conn:
            conn.execute("UPDATE tasks SET status = 'completed', locked_by = NULL, lock_expires_at = NULL WHERE id = ?", (tid,))

    def test_02_expired_lock_recovery_and_dlq(self) -> None:
        tid = self._insert_task(title="Stuck task", status="running")
        with db_session() as conn:
            conn.execute(
                "UPDATE tasks SET locked_by = 'dead-worker', lock_expires_at = '2020-01-01T00:00:00Z', attempt_count = 2, max_attempts = 3 WHERE id = ?",
                (tid,),
            )
        fake_redis = _FakeRedis(alive=True)
        q = RedisTaskQueue(client=fake_redis)
        reclaimed = reclaim_expired_locks(self.tenant_id, queue=q)
        self.assertGreaterEqual(reclaimed, 1)

        with db_session() as conn:
            row = conn.execute("SELECT status, locked_by FROM tasks WHERE id = ?", (tid,)).fetchone()
            self.assertEqual(row["status"], "failed")
            self.assertIsNone(row["locked_by"])
        self.assertIn(f"ai:dlq:{self.tenant_id}:tasks", fake_redis.lists)

    def test_03_cooperative_cancellation_saves_partial_steps(self) -> None:
        plan = {
            "steps": [
                {"step_id": "step-1", "order": 1, "tool_name": "knowledge_search"},
                {"step_id": "step-2", "order": 2, "tool_name": "calculator"},
            ]
        }
        tid = self._insert_task(title="Cancellable task", plan_json=plan)

        class CancellingGateway(ToolGateway):
            def execute(self, tool_name: str, payload: dict, allowed_tools=None) -> ToolResult:
                if payload.get("step_id") == "step-1":
                    with db_session() as c2:
                        c2.execute("UPDATE tasks SET cancel_requested_at = '2026-11-23T01:00:00Z' WHERE id = ?", (tid,))
                return super().execute(tool_name, payload, allowed_tools)

        process_pending_tasks(tool_gateway=CancellingGateway())
        with db_session() as conn:
            row = conn.execute("SELECT status, result FROM tasks WHERE id = ?", (tid,)).fetchone()
            self.assertEqual(row["status"], "cancelled")
            res = row["result"] if isinstance(row["result"], dict) else json.loads(row["result"])
            self.assertEqual(len(res["partial_steps"]), 1)

    def test_04_deadline_timeout_transitions_to_expired(self) -> None:
        tid = self._insert_task(title="Expired task", deadline_at="2020-01-01T00:00:00Z")
        process_pending_tasks()
        with db_session() as conn:
            row = conn.execute("SELECT status FROM tasks WHERE id = ?", (tid,)).fetchone()
            self.assertEqual(row["status"], "expired")

    def test_05_outbox_survives_redis_outage_and_publishes_on_recovery(self) -> None:
        with db_session() as conn:
            ev_id = enqueue_outbox_event(
                conn,
                tenant_id=self.tenant_id,
                source="ai.test",
                event_type="test.outage.v1",
                aggregate_type="task",
                aggregate_id=str(uuid4()),
                correlation_id=str(uuid4()),
                data={"ok": True},
            )

        down_redis = _FakeRedis(alive=False)
        q_down = RedisTaskQueue(client=down_redis)
        self.assertEqual(dispatch_outbox_events(queue=q_down, require_broker=True), 0)

        with db_session() as conn:
            ev = conn.execute("SELECT published_at, attempts, last_error FROM outbox_events WHERE id = ?", (ev_id,)).fetchone()
            self.assertIsNone(ev["published_at"])
            self.assertGreaterEqual(ev["attempts"], 1)
            self.assertEqual(ev["last_error"], "redis_broker_unavailable")
            conn.execute("UPDATE outbox_events SET next_attempt_at = '2020-01-01T00:00:00Z' WHERE id = ?", (ev_id,))

        up_redis = _FakeRedis(alive=True)
        q_up = RedisTaskQueue(client=up_redis)
        self.assertGreaterEqual(dispatch_outbox_events(queue=q_up, require_broker=True), 1)
        with db_session() as conn:
            ev2 = conn.execute("SELECT published_at, last_error FROM outbox_events WHERE id = ?", (ev_id,)).fetchone()
            self.assertIsNotNone(ev2["published_at"])
            self.assertIsNone(ev2["last_error"])


    def test_06_production_worker_requires_broker_for_outbox_dispatch(self) -> None:
        observed: list[bool] = []

        class StopWorkerLoop(Exception):
            pass

        def capture_dispatch(*, queue=None, require_broker: bool = False) -> int:
            observed.append(require_broker)
            return 0

        production_settings = SimpleNamespace(is_production=True, model_provider="auto", worker_poll_interval=0)
        with (
            patch("worker.main.settings", production_settings),
            patch("worker.main.validate_security_config"),
            patch("worker.main.init_db"),
            patch("worker.main.RedisTaskQueue", return_value=object()),
            patch("worker.main.process_pending_tasks", return_value=0),
            patch("worker.main.dispatch_outbox_events", side_effect=capture_dispatch),
            patch("worker.main.check_stale_agent_heartbeats", return_value=0),
            patch("worker.main.time.sleep", side_effect=StopWorkerLoop),
        ):
            with self.assertRaises(StopWorkerLoop):
                run_forever()

        self.assertEqual(observed, [True])


if __name__ == "__main__":
    unittest.main()
