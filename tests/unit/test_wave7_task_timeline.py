"""P07: task cancel with reason shown in the timeline.

Cancel already stored the reason (error_detail + audit metadata); this
verifies the new read side: GET /tasks/{id}/timeline surfaces it.
"""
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
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402


class TestTaskTimeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "w7-timeline"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": f"{slug}@example.test", "password": "Strong-W7-Password-2026!", "display_name": "W7", "tenant_name": "W7 WS", "tenant_slug": slug},
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Strong-W7-Password-2026!"})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
        cls.project_id = reg.json()["data"]["project_id"]

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_cancel_reason_visible_in_timeline(self) -> None:
        task = self.client.post("/api/v1/tasks", json={"project_id": self.project_id, "title": "t", "task_type": "general", "input": {}}, headers=self.headers)
        assert task.status_code in (200, 201, 202), task.text
        task_id = task.json()["data"]["id"]

        cancel = self.client.post(f"/api/v1/tasks/{task_id}/cancel", json={"reason": "no longer needed"}, headers=self.headers)
        self.assertIn(cancel.status_code, (200, 202), cancel.text)

        timeline = self.client.get(f"/api/v1/tasks/{task_id}/timeline", headers=self.headers)
        self.assertEqual(timeline.status_code, 200, timeline.text)
        data = timeline.json()["data"]
        self.assertEqual(data["cancel_reason"], "no longer needed")
        cancel_events = [e for e in data["events"] if e["action"] == "task.cancelled"]
        self.assertTrue(cancel_events, f"no task.cancelled event in {data['events']}")
        self.assertEqual(cancel_events[0]["reason"], "no longer needed")
        # Timeline is newest-first.
        times = [e["occurred_at"] for e in data["events"]]
        self.assertEqual(times, sorted(times, reverse=True))

    def test_unknown_task_404(self) -> None:
        from uuid import uuid4

        res = self.client.get(f"/api/v1/tasks/{uuid4()}/timeline", headers=self.headers)
        self.assertEqual(res.status_code, 404, res.text)


if __name__ == "__main__":
    unittest.main()
