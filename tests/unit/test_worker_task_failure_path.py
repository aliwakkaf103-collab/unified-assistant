from __future__ import annotations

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
from providers import ToolGateway, ToolResult  # noqa: E402
from providers.llm import LLMResponse  # noqa: E402
from providers.router import DEFAULT_MODEL_CATALOG  # noqa: E402
from worker import main as worker_main  # noqa: E402
from worker.main import TASK_FAILURE_NOTIFICATION_BODY, process_pending_tasks  # noqa: E402
from worker.queue import RedisTaskQueue  # noqa: E402

RAW_STEP_ERROR = "step exploded with internal detail ZQX-991"
RAW_SYNTH_ERROR = "synthesis exploded: provider key INTERNAL-XYZ-777"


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


class _OkRouter:
    def generate_with_fallback(self, **_kw):
        resp = LLMResponse(content="ملخص تجريبي", provider="gemini", model="gemini-test", tokens_in=5, tokens_out=5, latency_ms=1, is_actual_usage=False)
        return resp, DEFAULT_MODEL_CATALOG[0], "test"


class _FailingGateway(ToolGateway):
    def execute(self, tool_name: str, payload: dict, allowed_tools=None) -> ToolResult:
        return ToolResult(tool_name=tool_name, ok=False, output={}, error=RAW_STEP_ERROR)


def _one_step_plan() -> dict:
    return {"steps": [{"step_id": "s1", "order": 1, "tool_name": "knowledge_search"}]}


class TestWorkerTaskFailurePath(unittest.TestCase):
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

    def _insert_task(self, *, title: str, plan_json: dict | None = None, attempt_count: int = 0, max_attempts: int = 3, created_at: str = "2026-11-23T00:00:00Z") -> str:
        tid = str(uuid4())
        with db_session() as conn:
            conn.execute(
                """
                INSERT INTO tasks (id, tenant_id, project_id, created_by, title, task_type, priority, status, input, plan_json, operation_id, attempt_count, max_attempts, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 'research', 2, 'pending', '{"risk_level":"low","autonomy_level":2}', ?, ?, ?, ?, ?, ?)
                """,
                (tid, self.tenant_id, self.project_id, self.user_id, title, json.dumps(plan_json or {}), str(uuid4()), attempt_count, max_attempts, created_at, created_at),
            )
        return tid

    def _settle_task(self, tid: str) -> None:
        """Park a task so a later pass in this class never reclaims it."""
        with db_session() as conn:
            conn.execute("UPDATE tasks SET status = 'completed', next_retry_at = NULL, locked_by = NULL, lock_expires_at = NULL WHERE id = ?", (tid,))

    def test_01_first_failure_retries_with_backoff_and_stays_silent(self) -> None:
        tid = self._insert_task(title="WFP retry task", plan_json=_one_step_plan())
        fake = _FakeRedis()
        processed = process_pending_tasks(tool_gateway=_FailingGateway(), model_router=_OkRouter(), queue=RedisTaskQueue(client=fake))
        self.assertGreaterEqual(processed, 1)
        with db_session() as conn:
            row = conn.execute("SELECT status, attempt_count, next_retry_at, locked_by FROM tasks WHERE id = ?", (tid,)).fetchone()
            self.assertEqual(row["status"], "retrying")
            self.assertEqual(int(row["attempt_count"]), 1)
            self.assertIsNotNone(row["next_retry_at"])
            self.assertIsNone(row["locked_by"])
            payload_expr = "payload::text" if conn.dialect == "postgresql" else "payload"
            notif_count = conn.execute(f"SELECT COUNT(*) AS c FROM notifications WHERE {payload_expr} LIKE ?", (f"%{tid}%",)).fetchone()["c"]
            self.assertEqual(int(notif_count), 0)  # a retrying task does not spam the user
        self.assertNotIn(f"ai:dlq:{self.tenant_id}:tasks", fake.lists)
        self._settle_task(tid)

    def test_02_final_failure_fails_dlq_notifies_and_posts_chat_bubble(self) -> None:
        conv_id = str(uuid4())
        with db_session() as conn:
            conn.execute(
                "INSERT INTO conversations (id, tenant_id, project_id, title, created_by, created_at, updated_at) VALUES (?, ?, ?, 'WFP chat', ?, '2099-01-01T00:00:00Z', '2099-01-01T00:00:00Z')",  # newest conversation wins the bubble
                (conv_id, self.tenant_id, self.project_id, self.user_id),
            )
        tid = self._insert_task(title="WFP final fail", plan_json=_one_step_plan(), attempt_count=2, max_attempts=3)
        fake = _FakeRedis()
        process_pending_tasks(tool_gateway=_FailingGateway(), model_router=_OkRouter(), queue=RedisTaskQueue(client=fake))
        with db_session() as conn:
            row = conn.execute("SELECT status, attempt_count, locked_by FROM tasks WHERE id = ?", (tid,)).fetchone()
            self.assertEqual(row["status"], "failed")
            self.assertEqual(int(row["attempt_count"]), 3)
            self.assertIsNone(row["locked_by"])
            payload_expr = "payload::text" if conn.dialect == "postgresql" else "payload"
            notif = conn.execute(f"SELECT title, body FROM notifications WHERE {payload_expr} LIKE ? ORDER BY created_at DESC LIMIT 1", (f"%{tid}%",)).fetchone()
            self.assertIsNotNone(notif)
            self.assertEqual(notif["body"], TASK_FAILURE_NOTIFICATION_BODY)  # localized safe body, not raw exception text
            self.assertNotIn("ZQX-991", notif["body"])
            self.assertIn("ما قدرت", notif["body"])
            msg = conn.execute("SELECT sender_type, content FROM messages WHERE conversation_id = ? AND content LIKE ?", (conv_id, "%WFP final fail%")).fetchone()
            self.assertIsNotNone(msg)
            self.assertEqual(msg["sender_type"], "agent")
            self.assertIn("ما قدرت", msg["content"])
            self.assertNotIn("ZQX-991", msg["content"])
        dlq_key = f"ai:dlq:{self.tenant_id}:tasks"
        self.assertIn(dlq_key, fake.lists)
        entry = json.loads(fake.lists[dlq_key][-1])
        self.assertEqual(entry["task_id"], tid)
        self.assertIn("ZQX-991", entry["reason"])  # raw detail stays in the DLQ for operators

    def test_03_unexpected_exception_uses_backoff_path_and_keeps_other_commits(self) -> None:
        good = self._insert_task(title="WFP good task", plan_json=_one_step_plan(), created_at="2026-11-22T00:00:00Z")
        bad = self._insert_task(title="WFP bad task", plan_json=_one_step_plan(), created_at="2026-11-23T01:00:00Z")

        def flaky_synth(*, agent, tenant_id, task_title, step_outputs, router, remaining_budget_usd):
            if "bad task" in task_title:
                raise RuntimeError(RAW_SYNTH_ERROR)
            return {"summary": "تمام", "provider": "gemini", "model": "gemini-test", "tokens_in": 1, "tokens_out": 1, "cost_usd": 0.0, "is_actual_usage": False, "route_reason": "test", "agent_key": agent.agent_key}

        with patch.object(worker_main, "synthesize_with_agent", side_effect=flaky_synth):
            for _ in range(25):  # seeded demo tasks share the claim batch; loop passes until both are reached
                process_pending_tasks(tool_gateway=ToolGateway(), model_router=_OkRouter(), queue=RedisTaskQueue(client=_FakeRedis()))
                with db_session() as conn:
                    good_status = conn.execute("SELECT status FROM tasks WHERE id = ?", (good,)).fetchone()["status"]
                    bad_status = conn.execute("SELECT status FROM tasks WHERE id = ?", (bad,)).fetchone()["status"]
                if good_status != "pending" and bad_status != "pending":
                    break
        self.assertNotEqual(good_status, "pending")
        self.assertNotEqual(bad_status, "pending")
        with db_session() as conn:
            g = conn.execute("SELECT status FROM tasks WHERE id = ?", (good,)).fetchone()
            self.assertEqual(g["status"], "completed")  # the good task's commit survived the later crash
            b = conn.execute("SELECT status, attempt_count, next_retry_at, locked_by, error_detail FROM tasks WHERE id = ?", (bad,)).fetchone()
            self.assertEqual(b["status"], "retrying")
            self.assertEqual(int(b["attempt_count"]), 1)
            self.assertIsNotNone(b["next_retry_at"])
            self.assertIsNone(b["locked_by"])
            ed = b["error_detail"]
            self.assertIn("INTERNAL-XYZ-777", ed if isinstance(ed, str) else json.dumps(ed))  # technical detail kept in the task record
            payload_expr = "payload::text" if conn.dialect == "postgresql" else "payload"
            notif_count = conn.execute(f"SELECT COUNT(*) AS c FROM notifications WHERE {payload_expr} LIKE ?", (f"%{bad}%",)).fetchone()["c"]
            self.assertEqual(int(notif_count), 0)  # retrying stays silent
        self._settle_task(bad)

    def test_04_router_construction_failure_skips_pass_and_keeps_task_pending(self) -> None:
        tid = self._insert_task(title="WFP router config task", plan_json=_one_step_plan())
        worker_main._router_config_error_logged = False
        try:
            with patch.object(worker_main, "ModelRouter", side_effect=RuntimeError("missing API key")):
                processed = process_pending_tasks(model_router=None, model_provider=None)
            self.assertEqual(processed, 0)
            self.assertTrue(worker_main._router_config_error_logged)
            with db_session() as conn:
                row = conn.execute("SELECT status, locked_by FROM tasks WHERE id = ?", (tid,)).fetchone()
                self.assertEqual(row["status"], "pending")  # not claimed, not failed: waits for a fixed config
                self.assertIsNone(row["locked_by"])
        finally:
            worker_main._router_config_error_logged = False
        self._settle_task(tid)


if __name__ == "__main__":
    unittest.main()
