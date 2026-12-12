"""Body-carried ids are validated as UUIDs before any query runs (PG 500 -> 400).

Companion to the path-param sweep: create endpoints take project_id (and
memory approve takes supersedes_id) in the request BODY and used them
directly in WHERE clauses against UUID columns. A malformed value raised
'invalid input syntax' on PostgreSQL and surfaced as a 500. Each handler
now runs helpers.require_uuid first; malformed ids get 400
VALIDATION_ERROR. SQLite accepts any text, so on the test dialect a
well-formed-but-missing id still 404s and a malformed one now 400s before
touching the query.
"""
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
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402

BAD = "not-a-uuid"


class TestUuidBodyParams(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "uuid-body"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={
                "email": f"{slug}@example.test",
                "password": "Strong-Uuid-Password-2026!",
                "display_name": "Uuid",
                "tenant_name": "Uuid WS",
                "tenant_slug": slug,
            },
        )
        assert reg.status_code == 201, reg.text
        cls.project_id = reg.json()["data"]["project_id"]
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Strong-Uuid-Password-2026!"})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_conversation_create_bad_project_id_400(self):
        res = self.client.post("/api/v1/conversations", json={"project_id": BAD, "title": "x"}, headers=self.headers)
        self.assertEqual(res.status_code, 400, res.text)
        self.assertEqual(res.json()["error"]["code"], "VALIDATION_ERROR")

    def test_conversation_create_missing_project_still_404(self):
        res = self.client.post("/api/v1/conversations", json={"project_id": str(uuid4()), "title": "x"}, headers=self.headers)
        self.assertEqual(res.status_code, 404, res.text)

    def test_document_create_bad_project_id_400(self):
        res = self.client.post(
            "/api/v1/documents",
            json={"project_id": BAD, "filename": "f.pdf", "storage_key": "k", "mime_type": "application/pdf", "size_bytes": 1, "checksum": "abcdefgh"},
            headers=self.headers,
        )
        self.assertEqual(res.status_code, 400, res.text)

    def test_memory_approve_bad_supersedes_id_400(self):
        item = self.client.post(
            "/api/v1/memory/items",
            json={"subject": "uuid-body-test", "memory_type": "semantic", "category": "fact", "content": "held for review", "sensitivity": "restricted", "source": "test"},
            headers=self.headers,
        )
        self.assertIn(item.status_code, (200, 201), item.text)
        item_id = item.json()["data"]["id"]
        res = self.client.post(
            f"/api/v1/memory/items/{item_id}/approve",
            json={"decision": "active", "supersedes_id": BAD},
            headers=self.headers,
        )
        self.assertEqual(res.status_code, 400, res.text)
        self.assertEqual(res.json()["error"]["code"], "VALIDATION_ERROR")


if __name__ == "__main__":
    unittest.main()
