"""DELETE /admin/accounts/{id} returned a bare 500 on SQLite when the account owned rows
(its own tenant): the hard delete hit a foreign-key error. It now falls back to disabling
the login, as the PostgreSQL path already does."""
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
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

OWNER_EMAIL = "owner@ai-platform.local"
_PW = "Strong-Admin-Delete-2026!"
_ENV = ("DATABASE_URL", "A30_LOCKDOWN", "A30_LOCKDOWN_ALLOWED_EMAILS")


class TestAdminDeleteAccountSqlite(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._saved = {k: os.environ.get(k) for k in _ENV}
        os.environ["DATABASE_URL"] = _DB_URL
        os.environ["A30_LOCKDOWN"] = "false"
        os.environ["A30_LOCKDOWN_ALLOWED_EMAILS"] = OWNER_EMAIL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        res = cls.client.post("/api/v1/auth/session", json={"email": OWNER_EMAIL, "password": "Admin123!"})
        assert res.status_code == 200, res.text
        cls.owner = {"Authorization": f"Bearer {res.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        for k, v in cls._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_delete_account_with_owned_rows_is_not_a_500(self) -> None:
        email = "victim@example.test"
        reg = self.client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": _PW, "display_name": "Victim", "tenant_name": "Victim WS", "tenant_slug": "victim-ws"},
        )
        self.assertEqual(reg.status_code, 201, reg.text)
        accounts = self.client.get("/api/v1/admin/accounts", headers=self.owner).json()["data"]["accounts"]
        vid = next(a["id"] for a in accounts if a["email"] == email)
        r = self.client.delete(f"/api/v1/admin/accounts/{vid}", headers=self.owner)
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()["data"]
        self.assertEqual(data["id"], vid)
        self.assertTrue(data["deleted"] or data.get("disabled"), data)
        # either way the login must stop working
        login = TestClient(app, raise_server_exceptions=False).post("/api/v1/auth/session", json={"email": email, "password": _PW})
        self.assertIn(login.status_code, (401, 403), login.text)
        # the owner account is untouched and still works
        self.assertEqual(self.client.get("/api/v1/admin/health", headers=self.owner).status_code, 200)


if __name__ == "__main__":
    unittest.main()
