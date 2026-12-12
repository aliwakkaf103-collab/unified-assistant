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


class TestContactsSqlite(ApiCase):
    SLUG = "contactsql"

    def test_contacts_crud_works_on_sqlite(self) -> None:
        c, h = self.client, self.headers
        r = c.post("/api/v1/contacts", json={"name": "Ada", "email": "ada@example.test"}, headers=h)
        self.assertEqual(r.status_code, 201, r.text)
        cid = r.json()["data"]["id"]
        r = c.get("/api/v1/contacts", headers=h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([i["id"] for i in r.json()["data"]["items"]], [cid])
        r = c.patch(f"/api/v1/contacts/{cid}", json={"phone": "123"}, headers=h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(c.delete(f"/api/v1/contacts/{cid}", headers=h).status_code, 200)
        self.assertEqual(c.patch(f"/api/v1/contacts/{cid}", json={"phone": "1"}, headers=h).status_code, 404)


if __name__ == "__main__":
    unittest.main()
