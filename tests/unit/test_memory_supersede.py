"""Memory approve: ghost supersedes_id used to silently no-op (dangling pointer)
and supersedes_id == item_id flipped the item to 'superseded' right after the
decision (self-supersede state corruption). Both are now rejected."""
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


class TestMemorySupersede(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={
                "email": "supersede@example.test",
                "password": "Strong-Chat-Password-2026!",
                "display_name": "Sup",
                "tenant_name": "Sup WS",
                "tenant_slug": "supersede-ws",
            },
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": "supersede@example.test", "password": "Strong-Chat-Password-2026!"})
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

    def _item(self, subject: str) -> str:
        r = self.client.post(
            "/api/v1/memory/items",
            json={"subject": subject, "memory_type": "semantic", "content": "c", "source": "t"},
            headers=self.headers,
        )
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["data"]["id"]

    def test_ghost_supersede_rejected(self) -> None:
        item = self._item("ghost-target")
        r = self.client.post(
            f"/api/v1/memory/items/{item}/approve",
            json={"decision": "active", "supersedes_id": str(uuid4())},
            headers=self.headers,
        )
        self.assertEqual(r.status_code, 404, r.text)

    def test_self_supersede_rejected(self) -> None:
        item = self._item("self-target")
        r = self.client.post(
            f"/api/v1/memory/items/{item}/approve",
            json={"decision": "active", "supersedes_id": item},
            headers=self.headers,
        )
        self.assertEqual(r.status_code, 400, r.text)

    def test_real_supersede_still_works(self) -> None:
        old = self._item("old")
        new = self._item("new")
        r = self.client.post(
            f"/api/v1/memory/items/{new}/approve",
            json={"decision": "active", "supersedes_id": old},
            headers=self.headers,
        )
        self.assertEqual(r.status_code, 200, r.text)


if __name__ == "__main__":
    unittest.main()
