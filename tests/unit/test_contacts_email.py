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


class TestContactsEmail(ApiCase):
    SLUG = "cemail"

    def test_malformed_emails_rejected(self) -> None:
        for bad in ("@", "a@", "@b.com", "a@b", "a b@c.com"):
            r = self.client.post("/api/v1/contacts", json={"name": "x", "email": bad}, headers=self.headers)
            self.assertEqual(r.status_code, 400, (bad, r.text))

    def test_email_trimmed_and_blank_is_null(self) -> None:
        r = self.client.post("/api/v1/contacts", json={"name": "x", "email": " a@b.com "}, headers=self.headers)
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["data"]["email"], "a@b.com")
        cid = r.json()["data"]["id"]
        r = self.client.patch(f"/api/v1/contacts/{cid}", json={"email": "bad"}, headers=self.headers)
        self.assertEqual(r.status_code, 400, r.text)
        r = self.client.patch(f"/api/v1/contacts/{cid}", json={"email": "  "}, headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIsNone(r.json()["data"]["email"])


if __name__ == "__main__":
    unittest.main()
