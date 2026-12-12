"""P09: memory item revise + version history (supersede chain), tenant isolation."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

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

_PW = "Strong-P09-Password-2026!"


def _register(client: TestClient, slug: str) -> dict[str, str]:
    email = f"{slug}@example.test"
    reg = client.post("/api/v1/auth/register", json={"email": email, "password": _PW, "display_name": slug, "tenant_name": f"{slug} WS", "tenant_slug": f"{slug}-ws"})
    assert reg.status_code == 201, reg.text
    login = TestClient(app, raise_server_exceptions=False).post("/api/v1/auth/session", json={"email": email, "password": _PW})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


class TestMemoryVersions(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.a = _register(cls.client, "p09a")
        cls.b = _register(cls.client, "p09b")

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _active_item(self, subject: str, content: str) -> str:
        r = self.client.post("/api/v1/memory/items", json={"subject": subject, "memory_type": "semantic", "category": "fact", "content": content, "source": "test"}, headers=self.a)
        self.assertIn(r.status_code, (200, 201), r.text)
        iid = r.json()["data"]["id"]
        if r.json()["data"].get("status") != "active":
            ap = self.client.post(f"/api/v1/memory/items/{iid}/approve", json={"decision": "active"}, headers=self.a)
            self.assertEqual(ap.status_code, 200, ap.text)
        return iid

    def test_revise_builds_chain_and_blocks_old_versions(self) -> None:
        v1 = self._active_item("p09 city", "Ali lives in Damascus Syria")
        r = self.client.post(f"/api/v1/memory/items/{v1}/revise", json={"content": "Ali lives in Aleppo Syria"}, headers=self.a)
        self.assertEqual(r.status_code, 201, r.text)
        v2 = r.json()["data"]["id"]
        self.assertEqual(r.json()["data"]["supersedes_id"], v1)
        r3 = self.client.post(f"/api/v1/memory/items/{v2}/revise", json={"content": "Ali lives in Homs Syria", "confidence": 0.9}, headers=self.a)
        self.assertEqual(r3.status_code, 201, r3.text)
        v3 = r3.json()["data"]["id"]
        # history from any member of the chain is the same, oldest first
        for start in (v1, v2, v3):
            h = self.client.get(f"/api/v1/memory/items/{start}/history", headers=self.a)
            self.assertEqual(h.status_code, 200, h.text)
            d = h.json()["data"]
            self.assertEqual([i["id"] for i in d["items"]], [v1, v2, v3])
            self.assertEqual(d["current_id"], v3)
            self.assertEqual([i["status"] for i in d["items"]], ["superseded", "superseded", "active"])
            self.assertEqual([i["is_current"] for i in d["items"]], [False, False, True])
        # an old version can no longer be edited
        old = self.client.post(f"/api/v1/memory/items/{v1}/revise", json={"content": "stale edit"}, headers=self.a)
        self.assertEqual(old.status_code, 409, old.text)
        # no-op edit rejected
        same = self.client.post(f"/api/v1/memory/items/{v3}/revise", json={"content": "Ali lives in Homs Syria"}, headers=self.a)
        self.assertEqual(same.status_code, 400, same.text)

    def test_delete_removes_every_revision(self) -> None:
        from app.db import db_session

        v1 = self._active_item("p09 del", "old private text about the doctor")
        v2 = self.client.post(f"/api/v1/memory/items/{v1}/revise", json={"content": "middle private text"}, headers=self.a).json()["data"]["id"]
        v3 = self.client.post(f"/api/v1/memory/items/{v2}/revise", json={"content": "newest private text"}, headers=self.a).json()["data"]["id"]
        # delete from the middle of the chain: all three must go
        self.assertEqual(self.client.delete(f"/api/v1/memory/items/{v2}", headers=self.a).status_code, 200)
        for iid in (v1, v2, v3):
            self.assertEqual(self.client.get(f"/api/v1/memory/items/{iid}/history", headers=self.a).status_code, 404)
        with db_session() as conn:
            rows = conn.execute("SELECT id, status, content, embedding FROM memory_items WHERE id IN (?, ?, ?)", (v1, v2, v3)).fetchall()
        self.assertEqual(len(rows), 3)
        for r in rows:
            self.assertEqual(r["status"], "deleted")
            self.assertEqual(r["content"], "")
            self.assertIsNone(r["embedding"])

    def test_validation_secret_and_isolation(self) -> None:
        v1 = self._active_item("p09 iso", "plain fact about travel plans")
        self.assertEqual(self.client.post("/api/v1/memory/items/nope/revise", json={"content": "x"}, headers=self.a).status_code, 400)
        self.assertEqual(self.client.get("/api/v1/memory/items/nope/history", headers=self.a).status_code, 400)
        self.assertEqual(self.client.post(f"/api/v1/memory/items/{uuid4()}/revise", json={"content": "x"}, headers=self.a).status_code, 404)
        self.assertEqual(self.client.post(f"/api/v1/memory/items/{v1}/revise", json={"content": "my password is hunter2 and api_key=sk-abcdefghijklmnopqrstuvwxyz123456"}, headers=self.a).status_code, 400)
        # another tenant sees 404 for both routes
        self.assertEqual(self.client.post(f"/api/v1/memory/items/{v1}/revise", json={"content": "hijack attempt text"}, headers=self.b).status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/memory/items/{v1}/history", headers=self.b).status_code, 404)
        # unauthenticated
        self.assertIn(self.client.get(f"/api/v1/memory/items/{v1}/history").status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()
