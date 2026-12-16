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
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402

_PW = "Strong-Refresh-Password-2026!"


class TestRefreshCarriesTokenVersion(unittest.TestCase):
    """After a password reset bumps token_version, a refreshed access token must still authenticate."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        auth_rate_limiter.reset()
        cls.email = "refreshver@example.test"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": cls.email, "password": _PW, "display_name": "RV", "tenant_name": "RV WS", "tenant_slug": "refreshver-ws"},
        )
        assert reg.status_code == 201, reg.text
        cls.user_id = reg.json()["data"]["user_id"]

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        if cls._old_db_url is not None:
            os.environ["DATABASE_URL"] = cls._old_db_url
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_refreshed_access_token_works_after_version_bump(self):
        login = self.client.post("/api/v1/auth/session", json={"email": self.email, "password": _PW})
        self.assertEqual(login.status_code, 200, login.text)
        refresh_token = login.json()["data"]["refresh_token"]

        # Simulate a completed password reset: token_version 0 -> 1.
        with db_session(_TEST_DB_URL) as conn:
            conn.execute("UPDATE users SET token_version = token_version + 1 WHERE id = ?", (self.user_id,))

        refreshed = self.client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
        self.assertEqual(refreshed.status_code, 200, refreshed.text)
        new_access = refreshed.json()["data"]["access_token"]

        me = self.client.get("/api/v1/me", headers={"Authorization": f"Bearer {new_access}"})
        self.assertEqual(me.status_code, 200, me.text)


if __name__ == "__main__":
    unittest.main()
