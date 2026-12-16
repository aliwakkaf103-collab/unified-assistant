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


class TestAuditCursorTies(ApiCase):
    SLUG = "audtie"

    def test_same_timestamp_events_are_all_returned(self) -> None:
        me = self.client.get("/api/v1/me", headers=self.headers).json()["data"]
        tid = me["memberships"][0]["tenant_id"]
        ids = [str(uuid4()) for _ in range(5)]  # audit_events.id is uuid on PG
        with db_session(tenant_id=tid) as conn:
            for i in range(5):
                conn.execute(
                    "INSERT INTO audit_events (id, tenant_id, actor_type, action, resource_type, outcome, occurred_at) VALUES (?, ?, 'user', 'tie.test', 'tie', 'success', '2030-01-01T00:00:00Z')",
                    (ids[i], tid),
                )
        for order in ("desc", "asc"):
            seen, url = [], f"/api/v1/audit/events?action=tie.test&limit=2&sort_order={order}"
            for _ in range(10):
                d = self.client.get(url, headers=self.headers).json()["data"]
                seen += [e["id"] for e in d["items"]]
                if not d["next_cursor"]:
                    break
                url = f"/api/v1/audit/events?action=tie.test&limit=2&sort_order={order}&cursor={d['next_cursor']}"
            self.assertEqual(sorted(seen), sorted(ids), order)


if __name__ == "__main__":
    unittest.main()
