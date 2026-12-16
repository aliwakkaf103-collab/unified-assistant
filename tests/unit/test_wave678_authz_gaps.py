"""Wave 6/7/8 API authz gap tests (audit: docs carried in the branch report).

Fills the missing 401 (logged-out) and cross-tenant 404 cases for routes the
existing wave test files cover only functionally:
- POST /memory/import (P11), GET /knowledge/citations (P24),
  POST /documents/{id}/reindex (P23), GET /tasks/{id}/timeline (P07),
  POST /conversations/{id}/pin (Wave 6): anonymous -> 401.
- Cross-tenant task comments/timeline and conversation pin -> 404
  (tenant-scoped lookups must not leak existence).
Validation coverage already exists in test_wave7_user_prefs,
test_wave7_memory_bulk, test_wave8_api and test_memory_import_p11.
"""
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
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

_PW = "Strong-W678-Password-2026!"


def _register(client: TestClient, slug: str) -> tuple[dict, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": f"{slug}@example.test", "password": _PW, "display_name": slug, "tenant_name": f"{slug} WS", "tenant_slug": slug},
    )
    assert reg.status_code == 201, reg.text
    login = client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": _PW})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}, reg.json()["data"]["project_id"]


class TestWave678AuthzGaps(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.anon = TestClient(app, raise_server_exceptions=False)
        cls.a, project_id = _register(cls.client, "w678-a")
        cls.b, _ = _register(cls.client, "w678-b")
        task = cls.client.post("/api/v1/tasks", json={"project_id": project_id, "title": "gap", "task_type": "general", "input": {}}, headers=cls.a)
        assert task.status_code in (200, 201, 202), task.text
        cls.task_id = task.json()["data"]["id"]
        conv = cls.client.post("/api/v1/conversations", json={"title": "gap chat", "project_id": project_id}, headers=cls.a)
        assert conv.status_code == 201, conv.text
        cls.conv_id = conv.json()["data"]["id"]

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_memory_import_requires_auth(self) -> None:
        self.assertEqual(self.anon.post("/api/v1/memory/import", json={"markdown": "- x"}).status_code, 401)

    def test_citations_requires_auth(self) -> None:
        self.assertEqual(self.anon.get("/api/v1/knowledge/citations", params={"query": "x"}).status_code, 401)

    def test_reindex_requires_auth(self) -> None:
        self.assertEqual(self.anon.post(f"/api/v1/documents/{uuid4()}/reindex").status_code, 401)

    def test_task_timeline_requires_auth(self) -> None:
        self.assertEqual(self.anon.get(f"/api/v1/tasks/{uuid4()}/timeline").status_code, 401)

    def test_pin_requires_auth(self) -> None:
        self.assertEqual(self.anon.post(f"/api/v1/conversations/{uuid4()}/pin", json={"pinned": True}).status_code, 401)

    def test_cross_tenant_task_routes_are_404(self) -> None:
        # Tenant B must not learn that tenant A's task exists.
        self.assertEqual(self.client.get(f"/api/v1/tasks/{self.task_id}/comments", headers=self.b).status_code, 404)
        self.assertEqual(self.client.post(f"/api/v1/tasks/{self.task_id}/comments", json={"body": "hi"}, headers=self.b).status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/tasks/{self.task_id}/timeline", headers=self.b).status_code, 404)

    def test_cross_tenant_conversation_pin_is_404(self) -> None:
        self.assertEqual(self.client.post(f"/api/v1/conversations/{self.conv_id}/pin", json={"pinned": True}, headers=self.b).status_code, 404)


if __name__ == "__main__":
    unittest.main()
