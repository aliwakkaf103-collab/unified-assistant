"""A soft-deleted (erased) memory item must stay deleted: approve used to flip it back to active with empty content, and a deleted item used as supersede target was silently re-labelled superseded."""
from __future__ import annotations

from uuid import uuid4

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
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

_PW = "Strong-B6-Password-2026!"


def _register(client: TestClient, slug: str) -> dict[str, str]:
    email = f"{slug}@example.test"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": _PW, "display_name": slug, "tenant_name": f"{slug} WS", "tenant_slug": f"{slug}-ws"},
    )
    assert reg.status_code == 201, reg.text
    login = TestClient(app, raise_server_exceptions=False).post("/api/v1/auth/session", json={"email": email, "password": _PW})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


class ApiCase(unittest.TestCase):
    SLUGS: tuple[str, ...] = ("alpha", "beta")

    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.hdrs = [_register(cls.client, s) for s in cls.SLUGS]
        cls.a = cls.hdrs[0]

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def req(self, method: str, path: str, hdrs=None, **kw):
        # cookie-less client so the bearer header alone decides identity
        c = TestClient(app, raise_server_exceptions=False)
        return c.request(method, path, headers=hdrs if hdrs is not None else self.a, **kw)


class TestDeletedMemoryStaysDeleted(ApiCase):
    def _item(self, subject: str, content: str = "likes tea", hdrs=None) -> str:
        r = self.req("POST", "/api/v1/memory/items", hdrs=hdrs, json={"subject": subject, "memory_type": "semantic", "content": content, "source": "t"})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["data"]["id"]

    def _row(self, item_id: str) -> dict:
        tid = self.req("GET", "/api/v1/me").json()["data"]["active_tenant_id"]
        with db_session(tenant_id=tid) as conn:
            return dict(conn.execute("SELECT * FROM memory_items WHERE id = ?", (item_id,)).fetchone())

    def test_deleted_item_cannot_be_approved_back_to_active(self) -> None:
        item = self._item("zombie", "to be deleted")
        self.req("DELETE", f"/api/v1/memory/items/{item}")
        r = self.req("POST", f"/api/v1/memory/items/{item}/approve", json={"decision": "active"})
        self.assertIn(r.status_code, (404, 409), r.text)
        self.assertEqual(self._row(item)["status"], "deleted")

    def test_deleted_item_cannot_be_used_as_supersede_target(self) -> None:
        old = self._item("old-fact", "old")
        new = self._item("new-fact", "new fact content")
        self.req("DELETE", f"/api/v1/memory/items/{old}")
        r = self.req("POST", f"/api/v1/memory/items/{new}/approve", json={"decision": "active", "supersedes_id": old})
        self.assertIn(r.status_code, (404, 409), r.text)
        self.assertEqual(self._row(old)["status"], "deleted")


if __name__ == "__main__":
    unittest.main()
