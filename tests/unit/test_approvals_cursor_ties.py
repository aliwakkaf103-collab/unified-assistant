from __future__ import annotations

import os
import sys
import tempfile
import unittest
from uuid import uuid4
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


class TestApprovalsCursorTies(ApiCase):
    SLUG = "apprcursor"

    def test_rows_with_identical_created_at_are_all_paged(self) -> None:
        from app.db import db_session

        with db_session() as conn:
            row = conn.execute("SELECT tenant_id, id FROM projects ORDER BY created_at DESC LIMIT 1").fetchone()
            tenant_id = str(row["tenant_id"])
            project_id = str(row["id"])
            for _ in range(5):
                conn.execute(
                    "INSERT INTO approval_requests (id, tenant_id, project_id, action_type, risk_level, payload_hash, status, expires_at, created_at)"
                    " VALUES (?, ?, ?, 'external_notify', 'high', 'h', 'pending', '2999-01-01T00:00:00Z', '2026-06-01T00:00:00Z')",
                    (str(uuid4()), tenant_id, project_id),
                )
        seen: list[str] = []
        cursor = None
        for _ in range(10):
            url = "/api/v1/approvals?status=pending&limit=2" + (f"&cursor={cursor}" if cursor else "")
            r = self.client.get(url, headers=self.headers)
            self.assertEqual(r.status_code, 200, r.text)
            data = r.json()["data"]
            seen += [i["id"] for i in data["items"]]
            cursor = data["next_cursor"]
            if not cursor:
                break
            cursor = cursor.replace("|", "%7C").replace("+", "%2B")
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(len(seen), 5)


if __name__ == "__main__":
    unittest.main()
