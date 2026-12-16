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


class TestIntegrationProjectScope(ApiCase):
    SLUG = "intproj"

    def _body(self, project_id):
        return {"project_id": project_id, "provider": "custom", "name": "n", "credential_ref": "vault://x"}

    def test_unknown_project_rejected(self) -> None:
        r = self.client.post("/api/v1/integrations", json=self._body(str(uuid4())), headers=self.headers)
        self.assertEqual(r.status_code, 404, r.text)

    def test_own_project_accepted(self) -> None:
        p = self.client.post("/api/v1/projects", json={"key": "intproj-p", "name": "P", "description": ""}, headers=self.headers)
        pid = p.json()["data"]["id"]
        self.assertEqual(self.client.post("/api/v1/integrations", json=self._body(pid), headers=self.headers).status_code, 201)
        self.assertEqual(self.client.post("/api/v1/integrations", json=self._body(None), headers=self.headers).status_code, 201)


if __name__ == "__main__":
    unittest.main()
