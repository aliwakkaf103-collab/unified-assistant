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



def _parse_ts(value):
    from datetime import datetime
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


class TestContactsPatchResponse(ApiCase):
    SLUG = "cpatch"

    def test_patch_returns_same_shape_as_create(self) -> None:
        c, h = self.client, self.headers
        created = c.post("/api/v1/contacts", json={"name": "Ada"}, headers=h).json()["data"]
        patched = c.patch(f"/api/v1/contacts/{created['id']}", json={"phone": "123"}, headers=h).json()["data"]
        self.assertEqual(set(patched), set(created))
        # Compare instants, not text: PG round-trips timestamptz with a local
        # offset while create returns the app's Z-form string.
        p_created, c_created = _parse_ts(patched["created_at"]), _parse_ts(created["created_at"])
        self.assertEqual(p_created, c_created)
        self.assertGreaterEqual(_parse_ts(patched["updated_at"]), c_created)


if __name__ == "__main__":
    unittest.main()
