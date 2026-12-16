"""Memory approve/delete/auto-curate edge cases: deleted items stay deleted, authz and tenant scoping, validation, soft-delete wipes content."""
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


class TestMemoryApproveDelete(ApiCase):
    def _item(self, subject: str, content: str = "likes tea", hdrs=None) -> str:
        r = self.req("POST", "/api/v1/memory/items", hdrs=hdrs, json={"subject": subject, "memory_type": "semantic", "content": content, "source": "t"})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["data"]["id"]

    def _row(self, item_id: str) -> dict:
        tid = self.req("GET", "/api/v1/me").json()["data"]["active_tenant_id"]
        with db_session(tenant_id=tid) as conn:
            return dict(conn.execute("SELECT * FROM memory_items WHERE id = ?", (item_id,)).fetchone())

    def test_delete_wipes_content_and_embedding_and_second_delete_is_404(self) -> None:
        item = self._item("del-me", "secret value")
        r = self.req("DELETE", f"/api/v1/memory/items/{item}")
        self.assertEqual(r.status_code, 200, r.text)
        row = self._row(item)
        self.assertEqual((row["status"], row["content"]), ("deleted", ""))
        self.assertIsNone(row["embedding"])
        self.assertEqual(self.req("DELETE", f"/api/v1/memory/items/{item}").status_code, 404)

    def test_approve_validation_and_not_found(self) -> None:
        item = self._item("validate")
        for body in ({"decision": "deleted"}, {"decision": "candidate"}, {}):
            self.assertEqual(self.req("POST", f"/api/v1/memory/items/{item}/approve", json=body).status_code, 422, body)
        self.assertEqual(self.req("POST", "/api/v1/memory/items/not-a-uuid/approve", json={"decision": "active"}).status_code, 400)
        self.assertEqual(self.req("POST", f"/api/v1/memory/items/{uuid4()}/approve", json={"decision": "active"}).status_code, 404)

    def test_reject_sets_reviewer_and_is_audited_state(self) -> None:
        item = self._item("reject-me", "weird thing 123")
        r = self.req("POST", f"/api/v1/memory/items/{item}/approve", json={"decision": "rejected"})
        self.assertEqual(r.status_code, 200, r.text)
        row = self._row(item)
        self.assertEqual(row["status"], "rejected")
        self.assertTrue(row["reviewed_by"] and row["reviewed_at"])

    def test_other_tenant_cannot_approve_delete_or_supersede(self) -> None:
        mine = self._item("mine", "mine content")
        theirs = self._item("theirs", "their content", hdrs=self.hdrs[1])
        b = self.hdrs[1]
        self.assertEqual(self.req("POST", f"/api/v1/memory/items/{mine}/approve", hdrs=b, json={"decision": "rejected"}).status_code, 404)
        self.assertEqual(self.req("DELETE", f"/api/v1/memory/items/{mine}", hdrs=b).status_code, 404)
        r = self.req("POST", f"/api/v1/memory/items/{mine}/approve", json={"decision": "active", "supersedes_id": theirs})
        self.assertEqual(r.status_code, 404, r.text)
        self.assertNotEqual(self._row(mine)["status"], "deleted")

    def test_auto_curate_returns_summary_that_adds_up(self) -> None:
        for i in range(3):
            self._item(f"curate-{i}", f"distinct fact number {i} about topic {i * 7}")
        r = self.req("POST", "/api/v1/memory/auto-curate")
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        self.assertEqual(d["processed"], d["promoted"] + d["rejected"] + d["kept"])
        self.assertEqual(len(d["items"]), d["processed"])
        again = self.req("POST", "/api/v1/memory/auto-curate").json()["data"]
        self.assertLessEqual(again["processed"], d["kept"])  # only still-queued candidates are reprocessed

    def test_unauthenticated(self) -> None:
        c = TestClient(app, raise_server_exceptions=False)
        self.assertEqual(c.post(f"/api/v1/memory/items/{uuid4()}/approve", json={"decision": "active"}).status_code, 401)
        self.assertEqual(c.delete(f"/api/v1/memory/items/{uuid4()}").status_code, 401)
        self.assertEqual(c.post("/api/v1/memory/auto-curate").status_code, 401)


if __name__ == "__main__":
    unittest.main()
