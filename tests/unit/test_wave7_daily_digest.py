"""P03: daily digest as an in-app notification.

At most one per user per UTC day; disabled pref suppresses it; counts cover
tasks completed today and approvals still pending. In-app only.
"""
from __future__ import annotations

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
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.helpers import utc_now  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

_PW = "Strong-W7-Password-2026!"


class TestDailyDigest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        slug = "w7-digest"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": f"{slug}@example.test", "password": _PW, "display_name": "W7", "tenant_name": "W7 WS", "tenant_slug": slug},
        )
        assert reg.status_code == 201, reg.text
        cls.project_id = reg.json()["data"]["project_id"]
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": _PW})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
        me = cls.client.get("/api/v1/me", headers=cls.headers)
        cls.tenant_id = me.json()["data"]["active_tenant_id"]
        cls.user_id = me.json()["data"]["user"]["id"]

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_creates_once_per_day_with_counts(self) -> None:
        # One task completed today + one still running + one approval pending.
        task = self.client.post("/api/v1/tasks", json={"project_id": self.project_id, "title": "d", "task_type": "general", "input": {}}, headers=self.headers)
        assert task.status_code in (200, 201, 202), task.text
        task_id = task.json()["data"]["id"]
        with db_session(tenant_id=self.tenant_id) as conn:
            conn.execute("UPDATE tasks SET status = 'completed', updated_at = ? WHERE id = ?", (utc_now(), task_id))
            conn.execute(
                """INSERT INTO approval_requests (id, tenant_id, project_id, action_type, risk_level, payload_hash, reason, status, expires_at, created_at)
                   VALUES (?, ?, ?, 'agent.run', 'low', 'h', 'r', 'pending', '2999-01-01T00:00:00Z', ?)""",
                (str(uuid4()), self.tenant_id, self.project_id, utc_now()),
            )
        first = self.client.post("/api/v1/digest/daily", headers=self.headers)
        self.assertEqual(first.status_code, 201, first.text)
        data = first.json()["data"]
        self.assertTrue(data["created"])
        self.assertEqual(data["tasks_completed"], 1)
        self.assertEqual(data["approvals_pending"], 1)
        self.assertIn("1 tasks completed", data["notification"]["body"])

        second = self.client.post("/api/v1/digest/daily", headers=self.headers)
        self.assertEqual(second.status_code, 200, second.text)
        self.assertFalse(second.json()["data"]["created"])
        self.assertEqual(second.json()["data"]["reason"], "already_sent")
        self.assertEqual(second.json()["data"]["notification"]["id"], data["notification"]["id"])

        # It shows up in the normal notification list.
        listing = self.client.get("/api/v1/notifications", headers=self.headers)
        kinds = [n["notification_type"] for n in listing.json()["data"]["items"]]
        self.assertIn("daily_digest", kinds)

    def test_disabled_pref_suppresses(self) -> None:
        with db_session(tenant_id=self.tenant_id) as conn:
            conn.execute("DELETE FROM notifications WHERE tenant_id = ? AND notification_type = 'daily_digest'", (self.tenant_id,))
            conn.execute(
                "INSERT INTO notification_prefs (tenant_id, user_id, notification_type, enabled, updated_at) VALUES (?, ?, 'daily_digest', 0, ?)",
                (self.tenant_id, self.user_id, utc_now()),
            )
        res = self.client.post("/api/v1/digest/daily", headers=self.headers)
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["data"]["reason"], "disabled")
        with db_session(tenant_id=self.tenant_id) as conn:
            n = conn.execute("SELECT count(*) AS n FROM notifications WHERE tenant_id = ? AND notification_type = 'daily_digest'", (self.tenant_id,)).fetchone()["n"]
        self.assertEqual(int(n), 0)

    def test_unauthenticated_rejected(self) -> None:
        self.assertEqual(TestClient(app).post("/api/v1/digest/daily").status_code, 401)


if __name__ == "__main__":
    unittest.main()
