from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from pathlib import Path
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[1]
for pkg in (
    "apps/api",
    "apps/worker",
    "packages/domain",
    "packages/contracts",
    "packages/policies",
    "packages/providers",
):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

# Use an isolated temporary SQLite database for tests
TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from worker.main import dispatch_outbox_events, process_pending_tasks  # noqa: E402


class AIPlatformTestSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _login(self, email: str, password: str) -> dict[str, str]:
        res = self.client.post("/api/v1/auth/session", json={"email": email, "password": password})
        self.assertEqual(res.status_code, 200, res.text)
        token = res.json()["data"]["access_token"]
        return {"Authorization": f"Bearer {token}"}

    def test_01_health_endpoints(self) -> None:
        self.assertEqual(self.client.get("/api/v1/health/live").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/health/ready").status_code, 200)

    def test_02_tenant_isolation_and_idempotency(self) -> None:
        owner_hdrs = self._login("owner@ai-platform.local", "Admin123!")
        acme_hdrs = self._login("user@acme.local", "Acme123!")

        idem_key = str(uuid4())
        payload = {"key": "alpha-proj", "name": "مشروع ألفا", "description": "اختبار"}
        r1 = self.client.post("/api/v1/projects", json=payload, headers={**owner_hdrs, "Idempotency-Key": idem_key})
        self.assertEqual(r1.status_code, 201, r1.text)
        project_id = r1.json()["data"]["id"]

        # Same Idempotency-Key + same payload -> returns cached 201
        r2 = self.client.post("/api/v1/projects", json=payload, headers={**owner_hdrs, "Idempotency-Key": idem_key})
        self.assertEqual(r2.status_code, 201)
        self.assertEqual(r2.json()["data"]["id"], project_id)

        # Same Idempotency-Key + different payload -> 409 CONFLICT
        r3 = self.client.post(
            "/api/v1/projects",
            json={"key": "beta-proj", "name": "other", "description": ""},
            headers={**owner_hdrs, "Idempotency-Key": idem_key},
        )
        self.assertEqual(r3.status_code, 409)

        # Cross-tenant isolation: acme user cannot see default tenant's project
        cross = self.client.get(f"/api/v1/projects/{project_id}", headers=acme_hdrs)
        self.assertEqual(cross.status_code, 404)

    def test_03_agent_lifecycle_and_version_conflict(self) -> None:
        hdrs = self._login("owner@ai-platform.local", "Admin123!")
        proj_id = self.client.get("/api/v1/projects", headers=hdrs).json()["data"]["items"][0]["id"]

        d_res = self.client.post(
            "/api/v1/agents/definitions",
            json={"project_id": proj_id, "key": "researcher-1", "name": "وكيل البحث", "max_autonomy_level": 3},
            headers=hdrs,
        )
        self.assertEqual(d_res.status_code, 201, d_res.text)
        def_id = d_res.json()["data"]["id"]

        # Version mismatch -> 409
        bad_approve = self.client.post(
            f"/api/v1/agents/definitions/{def_id}/approve",
            json={"version": 99, "review_note": "wrong"},
            headers=hdrs,
        )
        self.assertEqual(bad_approve.status_code, 409)

        ok_approve = self.client.post(
            f"/api/v1/agents/definitions/{def_id}/approve",
            json={"version": 1, "review_note": "approved"},
            headers={**hdrs, "If-Match": '"1"'},
        )
        self.assertEqual(ok_approve.status_code, 200)

        inst_res = self.client.post(
            "/api/v1/agents/instances",
            json={"definition_id": def_id, "autonomy_level": 2},
            headers=hdrs,
        )
        self.assertEqual(inst_res.status_code, 202)
        inst_id = inst_res.json()["data"]["id"]

        stop_res = self.client.post(
            f"/api/v1/agents/instances/{inst_id}/stop",
            json={"graceful": True},
            headers=hdrs,
        )
        self.assertEqual(stop_res.status_code, 202)
        self.assertEqual(stop_res.json()["data"]["state"], "stopped")

    def test_04_task_execution_approval_and_outbox(self) -> None:
        hdrs = self._login("owner@ai-platform.local", "Admin123!")
        proj_id = self.client.get("/api/v1/projects", headers=hdrs).json()["data"]["items"][0]["id"]

        # Low-risk task executes automatically via worker
        t_low = self.client.post(
            "/api/v1/tasks",
            json={"project_id": proj_id, "title": "تحليل سوقي", "task_type": "research", "input": {"risk_level": "low", "autonomy_level": 2}},
            headers=hdrs,
        )
        self.assertEqual(t_low.status_code, 202)
        t_low_id = t_low.json()["data"]["id"]

        # High-risk task pauses for human approval
        t_high = self.client.post(
            "/api/v1/tasks",
            json={"project_id": proj_id, "title": "نشر إنتاجي", "task_type": "general", "input": {"risk_level": "high", "autonomy_level": 3}},
            headers=hdrs,
        )
        self.assertEqual(t_high.status_code, 202)
        t_high_id = t_high.json()["data"]["id"]

        process_pending_tasks()
        dispatched = dispatch_outbox_events()
        self.assertGreaterEqual(dispatched, 1)

        low_status = self.client.get(f"/api/v1/tasks/{t_low_id}", headers=hdrs).json()["data"]["status"]
        self.assertEqual(low_status, "completed")

        high_status = self.client.get(f"/api/v1/tasks/{t_high_id}", headers=hdrs).json()["data"]["status"]
        self.assertEqual(high_status, "awaiting_approval")

        # Approve high-risk task and run worker again
        approvals = self.client.get("/api/v1/approvals?status=pending", headers=hdrs).json()["data"]["items"]
        target_app = next(a for a in approvals if a["task_id"] == t_high_id)
        dec = self.client.post(
            f"/api/v1/approvals/{target_app['id']}/decision",
            json={"decision": "approved", "reason": "موافقة المشغل"},
            headers=hdrs,
        )
        self.assertEqual(dec.status_code, 200)

        process_pending_tasks()
        high_status_after = self.client.get(f"/api/v1/tasks/{t_high_id}", headers=hdrs).json()["data"]["status"]
        self.assertEqual(high_status_after, "completed")

    def test_06_posthog_auth_and_task_lifecycle_events(self) -> None:
        email = f"posthog-{uuid4().hex[:8]}@a30.local"
        password = "StrongPassword123!"
        # capture_event now lives in the split route modules (route-group split), so patch it where it is used.
        api_capture = MagicMock()
        with patch("app.main.auth_rate_limiter.allow", return_value=(True, 0)), patch("app.auth_api.capture_event", api_capture), patch(
            "app.tasks_api.capture_event", api_capture
        ), patch("app.agents_api.capture_event", api_capture):
            registered = self.client.post(
                "/api/v1/auth/register",
                json={
                    "email": email,
                    "password": password,
                    "display_name": "PostHog Test",
                    "tenant_name": "PostHog QA",
                    "tenant_slug": f"posthog-{uuid4().hex[:8]}",
                },
            )
            self.assertEqual(registered.status_code, 201, registered.text)

            login = self.client.post("/api/v1/auth/session", json={"email": email, "password": password})
            self.assertEqual(login.status_code, 200, login.text)
            token = login.json()["data"]["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # The registration transaction now provisions the first execution scope.
            project_id = registered.json()["data"]["project_id"]
            projects = self.client.get("/api/v1/projects", headers=headers)
            self.assertEqual(projects.status_code, 200, projects.text)
            self.assertTrue(
                any(item["id"] == project_id and item["key"] == "main" for item in projects.json()["data"]["items"]),
                "Registration must provision the user's primary project before task creation.",
            )

            created = self.client.post(
                "/api/v1/tasks",
                json={
                    "project_id": project_id,
                    "title": "Synthetic lifecycle verification",
                    "task_type": "research",
                    "input": {"risk_level": "low", "autonomy_level": 2},
                },
                headers=headers,
            )
            self.assertEqual(created.status_code, 202, created.text)
            task_id = created.json()["data"]["id"]

        api_events = [call.args[0] for call in api_capture.call_args_list]
        self.assertIn("user_registered", api_events)
        self.assertIn("user_logged_in", api_events)
        self.assertIn("task_created", api_events)

        with patch("worker.main.capture_event") as worker_capture:
            process_pending_tasks()

        task = self.client.get(f"/api/v1/tasks/{task_id}", headers=headers)
        self.assertEqual(task.status_code, 200, task.text)
        self.assertEqual(task.json()["data"]["status"], "completed")

        worker_calls = [
            call for call in worker_capture.call_args_list
            if call.args and call.args[0] == "task_completed"
        ]
        self.assertEqual(len(worker_calls), 1, worker_capture.call_args_list)
        properties = worker_calls[0].args[2]
        self.assertEqual(properties["task_type"], "research")
        self.assertNotIn("title", properties)
        self.assertNotIn("input", properties)
        self.assertNotIn("prompt", properties)
        self.assertNotIn("email", properties)

    def test_07_cancelled_task_cannot_be_approved(self) -> None:
        with patch("app.main.auth_rate_limiter.allow", return_value=(True, 0)):
            headers = self._login("owner@ai-platform.local", "Admin123!")
        project_id = self.client.get("/api/v1/projects", headers=headers).json()["data"]["items"][0]["id"]
        created = self.client.post(
            "/api/v1/tasks",
            json={
                "project_id": project_id,
                "title": "Cancelled sensitive operation",
                "task_type": "general",
                "input": {"risk_level": "high", "autonomy_level": 3},
            },
            headers=headers,
        )
        self.assertEqual(created.status_code, 202, created.text)
        task_id = created.json()["data"]["id"]
        process_pending_tasks()

        pending = self.client.get("/api/v1/approvals?status=pending", headers=headers).json()["data"]["items"]
        approval = next(item for item in pending if item["task_id"] == task_id)
        cancelled = self.client.post(
            f"/api/v1/tasks/{task_id}/cancel",
            json={"reason": "Owner cancelled before approval"},
            headers=headers,
        )
        self.assertEqual(cancelled.status_code, 202, cancelled.text)

        decision = self.client.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json={"decision": "approved", "reason": "Late approval attempt"},
            headers=headers,
        )
        self.assertEqual(decision.status_code, 409, decision.text)
        task = self.client.get(f"/api/v1/tasks/{task_id}", headers=headers).json()["data"]
        self.assertEqual(task["status"], "cancelled")
        with db_session() as conn:
            stored = conn.execute("SELECT status FROM approval_requests WHERE id = ?", (approval["id"],)).fetchone()
        self.assertEqual(stored["status"], "expired")

    def test_08_expired_approval_expires_waiting_task(self) -> None:
        with patch("app.main.auth_rate_limiter.allow", return_value=(True, 0)):
            headers = self._login("owner@ai-platform.local", "Admin123!")
        project_id = self.client.get("/api/v1/projects", headers=headers).json()["data"]["items"][0]["id"]
        created = self.client.post(
            "/api/v1/tasks",
            json={
                "project_id": project_id,
                "title": "Expired sensitive operation",
                "task_type": "general",
                "input": {"risk_level": "high", "autonomy_level": 3},
            },
            headers=headers,
        )
        self.assertEqual(created.status_code, 202, created.text)
        task_id = created.json()["data"]["id"]
        process_pending_tasks()

        pending = self.client.get("/api/v1/approvals?status=pending", headers=headers).json()["data"]["items"]
        approval = next(item for item in pending if item["task_id"] == task_id)
        with db_session() as conn:
            conn.execute(
                "UPDATE approval_requests SET expires_at = '2000-01-01T00:00:00Z' WHERE id = ?",
                (approval["id"],),
            )

        decision = self.client.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json={"decision": "approved", "reason": "Expired approval attempt"},
            headers=headers,
        )
        self.assertEqual(decision.status_code, 409, decision.text)
        task = self.client.get(f"/api/v1/tasks/{task_id}", headers=headers).json()["data"]
        self.assertEqual(task["status"], "expired")
        with db_session() as conn:
            stored = conn.execute("SELECT status FROM approval_requests WHERE id = ?", (approval["id"],)).fetchone()
        self.assertEqual(stored["status"], "expired")

    def test_05_memory_secret_guard_and_append_only_audit(self) -> None:
        hdrs = self._login("owner@ai-platform.local", "Admin123!")
        bad_mem = self.client.post(
            "/api/v1/memory/items",
            json={"subject": "keys", "memory_type": "semantic", "content": "sk-1234567890abcdefghijklmnop", "source": "chat"},
            headers=hdrs,
        )
        self.assertEqual(bad_mem.status_code, 400)

        ok_mem = self.client.post(
            "/api/v1/memory/items",
            json={"subject": "architecture", "memory_type": "semantic", "content": "Modular Monolith first", "source": "ADR-001"},
            headers=hdrs,
        )
        self.assertEqual(ok_mem.status_code, 201)
        mem_id = ok_mem.json()["data"]["id"]

        app_mem = self.client.post(f"/api/v1/memory/items/{mem_id}/approve", json={"decision": "active"}, headers=hdrs)
        self.assertEqual(app_mem.status_code, 200)

        # Verify audit_events cannot be deleted or updated
        with db_session() as conn:
            with self.assertRaises(sqlite3.DatabaseError):
                conn.execute("DELETE FROM audit_events")


if __name__ == "__main__":
    unittest.main()
