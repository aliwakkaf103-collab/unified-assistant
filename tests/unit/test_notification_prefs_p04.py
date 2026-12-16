"""P04: per-type notification preferences (GET/PUT), tenant isolation, and the creators respect them."""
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
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db, utc_now  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402
from app.services.gmail_token_maintenance import _notify_once_daily  # noqa: E402
from worker.main import _insert_task_notification  # noqa: E402

_PW = "Strong-P04-Password-2026!"
URL = "/api/v1/notifications/preferences"


def _register(client: TestClient, slug: str) -> tuple[dict[str, str], str]:
    email = f"{slug}@example.test"
    reg = client.post("/api/v1/auth/register", json={"email": email, "password": _PW, "display_name": slug, "tenant_name": f"{slug} WS", "tenant_slug": f"{slug}-ws"})
    assert reg.status_code == 201, reg.text
    login = TestClient(app, raise_server_exceptions=False).post("/api/v1/auth/session", json={"email": email, "password": _PW})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}, email


class TestNotificationPrefs(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.a, cls.a_email = _register(cls.client, "p04a")
        cls.b, cls.b_email = _register(cls.client, "p04b")

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _ids(self, email: str) -> tuple[str, str]:
        with db_session() as conn:
            u = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
            t = conn.execute("SELECT tenant_id FROM tenant_memberships WHERE user_id = ?", (u["id"],)).fetchone()
        return str(t["tenant_id"]), str(u["id"])

    def _types(self, headers) -> dict[str, bool]:
        r = self.client.get(URL, headers=headers)
        self.assertEqual(r.status_code, 200, r.text)
        return {i["type"]: i["enabled"] for i in r.json()["data"]["items"]}

    def test_requires_auth(self) -> None:
        self.assertEqual(self.client.get(URL).status_code, 401)
        self.assertEqual(self.client.put(URL, json={"preferences": {"task": False}}).status_code, 401)

    def test_default_all_on_then_put_and_get(self) -> None:
        self.assertEqual(self._types(self.a), {"task": True, "gmail_token_maintenance": True, "monitor_stuck_tasks": True, "monitor_site_down": True, "monitor_backup": True})
        r = self.client.put(URL, json={"preferences": {"task": False}}, headers=self.a)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self._types(self.a), {"task": False, "gmail_token_maintenance": True, "monitor_stuck_tasks": True, "monitor_site_down": True, "monitor_backup": True})
        # idempotent upsert, and turning back on
        self.assertEqual(self.client.put(URL, json={"preferences": {"task": False}}, headers=self.a).status_code, 200)
        self.assertEqual(self.client.put(URL, json={"preferences": {"task": True}}, headers=self.a).status_code, 200)
        self.assertTrue(self._types(self.a)["task"])

    def test_validation(self) -> None:
        r = self.client.put(URL, json={"preferences": {"nope": False}}, headers=self.a)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(self.client.put(URL, json={"preferences": {}}, headers=self.a).status_code, 422)
        self.assertEqual(self.client.put(URL, json={"preferences": {"task": "maybe"}}, headers=self.a).status_code, 422)
        self.assertEqual(self.client.put(URL, json={}, headers=self.a).status_code, 422)

    def test_isolated_between_users_and_tenants(self) -> None:
        self.client.put(URL, json={"preferences": {"gmail_token_maintenance": False}}, headers=self.a)
        self.assertTrue(self._types(self.b)["gmail_token_maintenance"])

    def test_put_writes_audit_with_allowed_actor_type(self) -> None:
        self.client.put(URL, json={"preferences": {"task": True}}, headers=self.a)
        tenant_id, _ = self._ids(self.a_email)
        with db_session(tenant_id=tenant_id) as conn:
            row = conn.execute("SELECT actor_type FROM audit_events WHERE tenant_id = ? AND action = 'notification.prefs.update' ORDER BY occurred_at DESC LIMIT 1", (tenant_id,)).fetchone()
        self.assertEqual(row["actor_type"], "user")

    def test_creators_respect_preferences(self) -> None:
        tenant_id, user_id = self._ids(self.b_email)

        def count(ntype: str) -> int:
            with db_session(tenant_id=tenant_id) as conn:
                return int(conn.execute("SELECT COUNT(*) AS n FROM notifications WHERE user_id = ? AND notification_type = ?", (user_id, ntype)).fetchone()["n"])

        now = utc_now()
        with db_session(tenant_id=tenant_id) as conn:
            _insert_task_notification(conn, tenant_id=tenant_id, user_id=user_id, title="t", body="b", task_id=str(uuid4()), now=now)
        self.assertEqual(count("task"), 1)
        self.assertEqual(self.client.put(URL, json={"preferences": {"task": False, "gmail_token_maintenance": False}}, headers=self.b).status_code, 200)
        with db_session(tenant_id=tenant_id) as conn:
            _insert_task_notification(conn, tenant_id=tenant_id, user_id=user_id, title="t2", body="b", task_id=str(uuid4()), now=now)
            sent = _notify_once_daily(conn, user_id=user_id, tenant_id=tenant_id, title="x", body="y", kind="refresh_failed")
        self.assertEqual(count("task"), 1)
        self.assertFalse(sent)
        self.assertEqual(count("gmail_token_maintenance"), 0)
        self.assertEqual(self.client.put(URL, json={"preferences": {"gmail_token_maintenance": True}}, headers=self.b).status_code, 200)
        with db_session(tenant_id=tenant_id) as conn:
            self.assertTrue(_notify_once_daily(conn, user_id=user_id, tenant_id=tenant_id, title="x", body="y", kind="refresh_failed"))
        self.assertEqual(count("gmail_token_maintenance"), 1)


if __name__ == "__main__":
    unittest.main()
