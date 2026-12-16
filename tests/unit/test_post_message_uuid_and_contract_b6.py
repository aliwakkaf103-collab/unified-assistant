"""POST /conversations/{id}/messages did not validate the id: a malformed id reached the UUID column on PostgreSQL (500) while SQLite hid it as a 404. Also covers message posting contract: sequence numbers, attachments validation, cross-tenant isolation."""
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


class TestPostMessage(ApiCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        r = cls.req(cls, "POST", "/api/v1/projects", json={"key": "msgproj", "name": "M"})
        assert r.status_code == 201, r.text
        cls.project_id = r.json()["data"]["id"]

    def _conv(self, hdrs=None) -> str:
        r = self.req("POST", "/api/v1/conversations", hdrs=hdrs, json={"project_id": self.project_id, "title": "c"})
        if r.status_code != 201:
            r = self.req("POST", "/api/v1/projects", hdrs=hdrs, json={"key": f"p{uuid4().hex[:6]}", "name": "x"})
            pid = r.json()["data"]["id"]
            r = self.req("POST", "/api/v1/conversations", hdrs=hdrs, json={"project_id": pid, "title": "c"})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["data"]["id"]

    def test_malformed_conversation_id_is_400_not_404(self) -> None:
        r = self.req("POST", "/api/v1/conversations/not-a-uuid/messages", json={"content": "hi"})
        self.assertEqual(r.status_code, 400, r.text)
        self.assertEqual(r.json()["error"]["code"], "VALIDATION_ERROR")

    def test_unknown_and_foreign_conversation_are_404(self) -> None:
        self.assertEqual(self.req("POST", f"/api/v1/conversations/{uuid4()}/messages", json={"content": "hi"}).status_code, 404)
        conv = self._conv()
        self.assertEqual(self.req("POST", f"/api/v1/conversations/{conv}/messages", hdrs=self.hdrs[1], json={"content": "hi"}).status_code, 404)
        self.assertEqual(self.req("GET", f"/api/v1/conversations/{conv}/messages", hdrs=self.hdrs[1]).status_code, 404)

    def test_content_validation(self) -> None:
        conv = self._conv()
        for body in ({"content": ""}, {"content": "   "}, {}, {"content": "x" * 32769}, {"content": "ok", "attachments": [{}] * 17}):
            r = self.req("POST", f"/api/v1/conversations/{conv}/messages", json=body)
            self.assertEqual(r.status_code, 422, f"{str(body)[:40]}: {r.text[:120]}")

    def test_unknown_attachment_refs_rejected_and_nothing_stored(self) -> None:
        conv = self._conv()
        for att in ({"type": "image", "attachment_id": str(uuid4())}, {"type": "document", "document_id": str(uuid4())}):
            r = self.req("POST", f"/api/v1/conversations/{conv}/messages", json={"content": "see", "attachments": [att]})
            self.assertEqual(r.status_code, 400, r.text)
        bad = self.req("POST", f"/api/v1/conversations/{conv}/messages", json={"content": "see", "attachments": [{"type": "image", "attachment_id": "nope"}]})
        self.assertEqual(bad.status_code, 400, bad.text)
        self.assertEqual(self.req("GET", f"/api/v1/conversations/{conv}/messages").json()["data"]["items"], [])

    def test_sequence_numbers_increase_and_listing_paginates(self) -> None:
        conv = self._conv()
        for i in range(3):
            r = self.req("POST", f"/api/v1/conversations/{conv}/messages", json={"content": f"m{i}"})
            self.assertEqual(r.status_code, 202, r.text)
        items = self.req("GET", f"/api/v1/conversations/{conv}/messages?limit=100").json()["data"]["items"]
        seqs = [m["sequence_no"] for m in items]
        self.assertEqual(seqs, sorted(set(seqs)))
        user_msgs = [m["content"] for m in items if m["sender_type"] == "user"]
        self.assertEqual(user_msgs, ["m0", "m1", "m2"])
        page = self.req("GET", f"/api/v1/conversations/{conv}/messages?limit=1").json()["data"]
        self.assertEqual(len(page["items"]), 1)
        self.assertEqual(page["next_cursor"], str(page["items"][0]["sequence_no"]))
        nxt = self.req("GET", f"/api/v1/conversations/{conv}/messages?limit=100&cursor={page['next_cursor']}").json()["data"]["items"]
        self.assertTrue(all(m["sequence_no"] > page["items"][0]["sequence_no"] for m in nxt))
        self.assertEqual(self.req("GET", f"/api/v1/conversations/{conv}/messages?limit=0").status_code, 422)
        self.assertEqual(self.req("GET", f"/api/v1/conversations/{conv}/messages?limit=101").status_code, 422)

    def test_unauthenticated(self) -> None:
        c = TestClient(app, raise_server_exceptions=False)
        self.assertEqual(c.post(f"/api/v1/conversations/{uuid4()}/messages", json={"content": "hi"}).status_code, 401)
        self.assertEqual(c.get(f"/api/v1/conversations/{uuid4()}/messages").status_code, 401)


if __name__ == "__main__":
    unittest.main()
