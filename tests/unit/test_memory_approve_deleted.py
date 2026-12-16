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


class TestMemoryApproveDeleted(ApiCase):
    SLUG = "memdel"

    def _mk(self, subject):
        r = self.client.post(
            "/api/v1/memory/items",
            json={"subject": subject, "memory_type": "semantic", "content": f"{subject} content", "source": "test"},
            headers=self.headers,
        )
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["data"]["id"]

    def test_deleted_item_cannot_be_revived_by_approve(self) -> None:
        mid = self._mk("revive-me")
        self.assertEqual(self.client.delete(f"/api/v1/memory/items/{mid}", headers=self.headers).status_code, 200)
        r = self.client.post(f"/api/v1/memory/items/{mid}/approve", json={"decision": "active"}, headers=self.headers)
        self.assertEqual(r.status_code, 404, r.text)

    def test_deleted_item_cannot_be_supersede_target(self) -> None:
        old, new = self._mk("old-one"), self._mk("new-one")
        self.client.delete(f"/api/v1/memory/items/{old}", headers=self.headers)
        r = self.client.post(f"/api/v1/memory/items/{new}/approve", json={"decision": "active", "supersedes_id": old}, headers=self.headers)
        self.assertEqual(r.status_code, 404, r.text)


if __name__ == "__main__":
    unittest.main()
