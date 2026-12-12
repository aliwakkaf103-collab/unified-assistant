from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402


class TestSignupPasswordPolicy(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(f"sqlite:///{TEST_DB_FILE.name}")
        cls.client = TestClient(app, raise_server_exceptions=False)

    def setUp(self) -> None:
        auth_rate_limiter.reset()

    def _register(self, email: str, password: str):
        slug = f"s03-{uuid4().hex[:8]}"
        return self.client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password, "display_name": "S03", "tenant_name": "S03 WS", "tenant_slug": slug},
        )

    def test_common_password_rejected(self):
        r = self._register(f"{uuid4().hex[:8]}@example.test", "Password123")
        self.assertEqual(r.status_code, 422, r.text)
        self.assertEqual(r.json()["error"]["code"], "WEAK_PASSWORD")

    def test_password_containing_email_rejected(self):
        email = f"{uuid4().hex[:8]}@example.test"
        r = self._register(email, f"{email}-Zq9!")
        self.assertEqual(r.status_code, 422, r.text)
        self.assertEqual(r.json()["error"]["code"], "WEAK_PASSWORD")

    def test_strong_password_accepted(self):
        r = self._register(f"{uuid4().hex[:8]}@example.test", "Tg7#kLm9!qZ2-s03")
        self.assertEqual(r.status_code, 201, r.text)


if __name__ == "__main__":
    unittest.main()
