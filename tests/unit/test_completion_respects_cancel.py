from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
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
from providers import ToolGateway  # noqa: E402
from worker.main import process_pending_tasks  # noqa: E402


class TestCompletionRespectsCancel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db(os.environ["DATABASE_URL"])
        with db_session() as conn:
            row = conn.execute("SELECT tenant_id, id, owner_id FROM projects LIMIT 1").fetchone()
            cls.tenant_id, cls.project_id, cls.user_id = str(row["tenant_id"]), str(row["id"]), str(row["owner_id"])

    @classmethod
    def tearDownClass(cls):
        os.path.exists(TEST_DB_FILE.name) and os.remove(TEST_DB_FILE.name)

    def test_cancel_during_synthesis_is_not_overwritten_by_completed(self):
        tid = str(uuid4())
        with db_session() as conn:
            conn.execute(
                "INSERT INTO tasks (id, tenant_id, project_id, created_by, title, task_type, priority, status, input, plan_json, operation_id, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, 'Cancel mid-synthesis', 'research', 2, 'pending', '{\"risk_level\":\"low\",\"autonomy_level\":2}', ?, ?, '2026-11-23T00:00:00Z', '2026-11-23T00:00:00Z')",
                (tid, self.tenant_id, self.project_id, self.user_id, json.dumps({"steps": [{"step_id": "step-1", "order": 1, "tool_name": "knowledge_search"}]}), str(uuid4())),
            )

        class Provider:
            def generate(self, prompt, context=None):
                return SimpleNamespace(content="late answer", tokens_used=5, cost_usd=0.0, model="mock")

        def cancel_on_budget_check(conn, **kw):
            # runs on the worker's own connection, after the step loop and before completion
            conn.execute("UPDATE tasks SET cancel_requested_at = '2026-11-23T01:00:00Z' WHERE id = ?", (tid,))
            return {"remaining_daily_usd": 100.0}

        with patch("worker.main.check_budget_before_execution", side_effect=cancel_on_budget_check):
            process_pending_tasks(model_provider=Provider(), tool_gateway=ToolGateway())
        with db_session() as conn:
            row = conn.execute("SELECT status, result, locked_by FROM tasks WHERE id = ?", (tid,)).fetchone()
        self.assertEqual(row["status"], "cancelled")
        self.assertIsNone(row["locked_by"])
        result = row["result"]
        if isinstance(result, str):  # jsonb comes back as dict on PG, text on SQLite
            result = json.loads(result)
        self.assertEqual(result["reason"], "cancelled")


if __name__ == "__main__":
    unittest.main()
