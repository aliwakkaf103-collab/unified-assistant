"""P17: GET /api/v1/support-contact serves SUPPORT_EMAIL / SUPPORT_WHATSAPP to the owner only."""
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

_PW = "Strong-P17-Password-2026!"
URL = "/api/v1/support-contact"


def _register_owner(client: TestClient, slug: str) -> dict[str, str]:
    email = f"{slug}@example.test"
    reg = client.post("/api/v1/auth/register", json={"email": email, "password": _PW, "display_name": slug, "tenant_name": f"{slug} WS", "tenant_slug": f"{slug}-ws"})
    assert reg.status_code == 201, reg.text
    login = TestClient(app, raise_server_exceptions=False).post("/api/v1/auth/session", json={"email": email, "password": _PW})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


class TestSupportContact(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        api_rate_limiter.reset()
        auth_rate_limiter.reset()
        init_db()
        cls.client = TestClient(app, raise_server_exceptions=False)

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old_db is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db

    def setUp(self) -> None:
        self._old_email = os.environ.pop("SUPPORT_EMAIL", None)
        self._old_wa = os.environ.pop("SUPPORT_WHATSAPP", None)

    def tearDown(self) -> None:
        if self._old_email is not None:
            os.environ["SUPPORT_EMAIL"] = self._old_email
        if self._old_wa is not None:
            os.environ["SUPPORT_WHATSAPP"] = self._old_wa

    def test_unauthenticated_is_401(self) -> None:
        res = self.client.get(URL)
        self.assertEqual(res.status_code, 401, res.text)

    def test_owner_gets_env_values(self) -> None:
        os.environ["SUPPORT_EMAIL"] = "owner@example.test"
        os.environ["SUPPORT_WHATSAPP"] = "+15510001111"
        headers = _register_owner(self.client, "p17owner1")
        res = self.client.get(URL, headers=headers)
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()["data"]
        self.assertEqual(data["email"], "owner@example.test")
        self.assertEqual(data["whatsapp"], "+15510001111")

    def test_unset_env_returns_nulls(self) -> None:
        headers = _register_owner(self.client, "p17owner2")
        res = self.client.get(URL, headers=headers)
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()["data"]
        self.assertIsNone(data["email"])
        self.assertIsNone(data["whatsapp"])


if __name__ == "__main__":
    unittest.main()
