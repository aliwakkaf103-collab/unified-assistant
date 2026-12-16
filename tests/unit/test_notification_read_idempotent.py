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

_PW = "Strong-Chat-Password-2026!"


class ApiCase(unittest.TestCase):
    SLUG = "b5"

    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        auth_rate_limiter.reset()
        email = f"{cls.SLUG}@example.test"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": _PW, "display_name": "B5", "tenant_name": "B5 WS", "tenant_slug": f"{cls.SLUG}-ws"},
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": email, "password": _PW})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        if cls._old_db_url is not None:
            os.environ["DATABASE_URL"] = cls._old_db_url
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)
import time  # noqa: E402

from app.db import db_session  # noqa: E402


class TestNotificationReadIdempotent(ApiCase):
    SLUG = "notifidem"

    def test_second_read_keeps_first_timestamp(self) -> None:
        me = self.client.get("/api/v1/me", headers=self.headers).json()["data"]
        uid = me["user"]["id"] if "user" in me else me["id"]
        tid = me["memberships"][0]["tenant_id"]
        with db_session(tenant_id=tid) as conn:
            conn.execute(
                "INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, body, payload, created_at) VALUES (?, ?, ?, 'info', 't', '', '{}', ?)",
                ("11111111-2222-3333-4444-555555555555", tid, uid, "2026-01-01T00:00:00Z"),
            )
        r1 = self.client.post("/api/v1/notifications/11111111-2222-3333-4444-555555555555/read", headers=self.headers)
        self.assertEqual(r1.status_code, 200, r1.text)
        time.sleep(0.01)
        r2 = self.client.post("/api/v1/notifications/11111111-2222-3333-4444-555555555555/read", headers=self.headers)
        self.assertEqual(r2.status_code, 200, r2.text)
        self.assertEqual(r1.json()["data"]["read_at"], r2.json()["data"]["read_at"])


if __name__ == "__main__":
    unittest.main()
