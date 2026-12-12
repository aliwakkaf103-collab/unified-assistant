"""P03 hardening: per-user/per-tenant isolation of the daily digest.

One user's digest must not suppress another user's, counts must not leak
across tenants, and each repeat call returns that user's own notification.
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


class TestDailyDigestIsolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.accounts = {}
        for slug in ("w7-iso-a", "w7-iso-b"):
            reg = cls.client.post(
                "/api/v1/auth/register",
                json={"email": f"{slug}@example.test", "password": _PW, "display_name": slug, "tenant_name": f"{slug} WS", "tenant_slug": slug},
            )
            assert reg.status_code == 201, reg.text
            login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": _PW})
            assert login.status_code == 200, login.text
            headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
            me = cls.client.get("/api/v1/me", headers=headers)
            cls.accounts[slug] = {
                "headers": headers,
                "project_id": reg.json()["data"]["project_id"],
                "tenant_id": me.json()["data"]["active_tenant_id"],
            }

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_digests_are_isolated_per_user_and_tenant(self) -> None:
        a, b = self.accounts["w7-iso-a"], self.accounts["w7-iso-b"]
        # Tenant A: one task completed today and one pending approval.
        task = self.client.post(
            "/api/v1/tasks",
            json={"project_id": a["project_id"], "title": "iso", "task_type": "general", "input": {}},
            headers=a["headers"],
        )
        assert task.status_code in (200, 201, 202), task.text
        with db_session(tenant_id=a["tenant_id"]) as conn:
            conn.execute("UPDATE tasks SET status = 'completed', updated_at = ? WHERE id = ?", (utc_now(), task.json()["data"]["id"]))
            conn.execute(
                """INSERT INTO approval_requests (id, tenant_id, project_id, action_type, risk_level, payload_hash, reason, status, expires_at, created_at)
                   VALUES (?, ?, ?, 'agent.run', 'low', 'h', 'r', 'pending', '2999-01-01T00:00:00Z', ?)""",
                (str(uuid4()), a["tenant_id"], a["project_id"], utc_now()),
            )

        # A gets its own digest with A's counts.
        first_a = self.client.post("/api/v1/digest/daily", headers=a["headers"])
        self.assertEqual(first_a.status_code, 201, first_a.text)
        data_a = first_a.json()["data"]
        self.assertTrue(data_a["created"])
        self.assertEqual(data_a["tasks_completed"], 1)
        self.assertEqual(data_a["approvals_pending"], 1)

        # B still gets its own digest; counts do not leak from A's tenant.
        first_b = self.client.post("/api/v1/digest/daily", headers=b["headers"])
        self.assertEqual(first_b.status_code, 201, first_b.text)
        data_b = first_b.json()["data"]
        self.assertTrue(data_b["created"])
        self.assertEqual(data_b["tasks_completed"], 0)
        self.assertEqual(data_b["approvals_pending"], 0)
        self.assertNotEqual(data_a["notification"]["id"], data_b["notification"]["id"])

        # Repeats return each user's own notification, not the other tenant's.
        second_a = self.client.post("/api/v1/digest/daily", headers=a["headers"])
        self.assertFalse(second_a.json()["data"]["created"])
        self.assertEqual(second_a.json()["data"]["reason"], "already_sent")
        self.assertEqual(second_a.json()["data"]["notification"]["id"], data_a["notification"]["id"])
        second_b = self.client.post("/api/v1/digest/daily", headers=b["headers"])
        self.assertEqual(second_b.json()["data"]["notification"]["id"], data_b["notification"]["id"])

        # Each digest row lives in its own tenant.
        with db_session(tenant_id=b["tenant_id"]) as conn:
            n = conn.execute("SELECT count(*) AS n FROM notifications WHERE tenant_id = ? AND notification_type = 'daily_digest'", (b["tenant_id"],)).fetchone()["n"]
        self.assertEqual(int(n), 1)


if __name__ == "__main__":
    unittest.main()
