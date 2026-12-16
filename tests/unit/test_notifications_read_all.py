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
from app.db import db_session  # noqa: E402


def seed_notifications(case, n, read_ids=()):
    me = case.client.get("/api/v1/me", headers=case.headers).json()["data"]
    uid = me["user"]["id"] if "user" in me else me["id"]
    tid = me["memberships"][0]["tenant_id"]
    ids = [str(uuid4()) for _ in range(n)]
    with db_session(tenant_id=tid) as conn:
        for i in range(n):
            conn.execute(
                "INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, body, payload, read_at, created_at) VALUES (?, ?, ?, 'info', ?, '', '{}', ?, ?)",
                (ids[i], tid, uid, f"t{i}", "2026-01-01T00:00:00Z" if i in read_ids else None, f"2026-01-01T00:00:{i:02d}.000000Z"),
            )
    return ids


class TestNotificationsReadAll(ApiCase):
    SLUG = "notifall"

    def test_read_all_marks_only_unread_and_is_idempotent(self) -> None:
        seed_notifications(self, 4, read_ids=(0,))
        r = self.client.post("/api/v1/notifications/read-all", headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["data"]["updated"], 3)
        items = self.client.get("/api/v1/notifications", headers=self.headers).json()["data"]["items"]
        self.assertTrue(all(i["read_at"] for i in items))
        self.assertEqual(self.client.post("/api/v1/notifications/read-all", headers=self.headers).json()["data"]["updated"], 0)


if __name__ == "__main__":
    unittest.main()
