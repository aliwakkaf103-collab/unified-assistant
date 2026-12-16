"""Documents register/list/get: tenant isolation, role gating, validation, soft-delete hiding."""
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
from uuid import uuid4  # noqa: E402


def _doc(**over):
    body = {"filename": "a.txt", "storage_key": f"k/{uuid4().hex}", "mime_type": "text/plain", "size_bytes": 5, "checksum": "abcdef0123"}
    body.update(over)
    return body


class TestDocumentsApi(ApiCase):
    SLUGS = ("docsa", "docsb")

    def _set_role(self, hdrs, role: str) -> None:
        me = self.req("GET", "/api/v1/me", hdrs=hdrs).json()["data"]
        with db_session() as conn:
            conn.set_user_context(me["user"]["id"])
            conn.set_tenant_context(me["active_tenant_id"])  # PG: RLS filters the UPDATE to 0 rows without it
            conn.execute("UPDATE tenant_memberships SET role = ? WHERE user_id = ? AND tenant_id = ?", (role, me["user"]["id"], me["active_tenant_id"]))

    def test_register_then_get_and_list_include_pending_doc(self) -> None:
        r = self.req("POST", "/api/v1/documents", hdrs=self.hdrs[0], json=_doc())
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["data"]["status"], "pending")
        did = r.json()["data"]["id"]
        got = self.req("GET", f"/api/v1/documents/{did}", hdrs=self.hdrs[0])
        self.assertEqual(got.status_code, 200)
        self.assertEqual(got.json()["data"]["filename"], "a.txt")
        ids = [d["id"] for d in self.req("GET", "/api/v1/documents", hdrs=self.hdrs[0]).json()["data"]["items"]]
        self.assertIn(did, ids)

    def test_other_tenant_cannot_see_document(self) -> None:
        did = self.req("POST", "/api/v1/documents", hdrs=self.hdrs[0], json=_doc()).json()["data"]["id"]
        self.assertEqual(self.req("GET", f"/api/v1/documents/{did}", hdrs=self.hdrs[1]).status_code, 404)
        ids = [d["id"] for d in self.req("GET", "/api/v1/documents", hdrs=self.hdrs[1]).json()["data"]["items"]]
        self.assertNotIn(did, ids)

    def test_soft_deleted_document_hidden_from_get_and_list(self) -> None:
        did = self.req("POST", "/api/v1/documents", hdrs=self.hdrs[0], json=_doc()).json()["data"]["id"]
        tid = self.req("GET", "/api/v1/me", hdrs=self.hdrs[0]).json()["data"]["active_tenant_id"]
        with db_session(tenant_id=tid) as conn:
            conn.execute("UPDATE documents SET status = 'deleted' WHERE id = ?", (did,))
        self.assertEqual(self.req("GET", f"/api/v1/documents/{did}", hdrs=self.hdrs[0]).status_code, 404)
        ids = [d["id"] for d in self.req("GET", "/api/v1/documents", hdrs=self.hdrs[0]).json()["data"]["items"]]
        self.assertNotIn(did, ids)

    def test_validation_rejects_bad_bodies(self) -> None:
        for bad in (_doc(size_bytes=-1), _doc(checksum="short"), _doc(filename=""), _doc(filename="x" * 256), _doc(mime_type="")):
            r = self.req("POST", "/api/v1/documents", hdrs=self.hdrs[0], json=bad)
            self.assertEqual(r.status_code, 422, bad)
            self.assertEqual(r.json()["error"]["code"], "VALIDATION_ERROR")

    def test_list_limit_bounds_and_malformed_id(self) -> None:
        for lim in (0, 101):
            self.assertEqual(self.req("GET", f"/api/v1/documents?limit={lim}", hdrs=self.hdrs[0]).status_code, 422)
        for _ in range(3):
            self.req("POST", "/api/v1/documents", hdrs=self.hdrs[0], json=_doc())
        self.assertEqual(len(self.req("GET", "/api/v1/documents?limit=2", hdrs=self.hdrs[0]).json()["data"]["items"]), 2)
        self.assertEqual(self.req("GET", "/api/v1/documents/not-a-uuid", hdrs=self.hdrs[0]).status_code, 400)

    def test_reviewer_role_has_no_document_access_and_unauthenticated_is_401(self) -> None:
        self._set_role(self.hdrs[1], "reviewer")
        self.assertEqual(self.req("GET", "/api/v1/documents", hdrs=self.hdrs[1]).status_code, 403)
        self.assertEqual(self.req("POST", "/api/v1/documents", hdrs=self.hdrs[1], json=_doc()).status_code, 403)
        self.assertEqual(TestClient(app, raise_server_exceptions=False).get("/api/v1/documents").status_code, 401)


if __name__ == "__main__":
    unittest.main()
