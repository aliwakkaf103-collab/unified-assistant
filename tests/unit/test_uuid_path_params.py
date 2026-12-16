"""Path ids are validated as UUIDs before any query runs (PG 500 -> 400).

Found 2026-12-03 (parent-priority audit following the chat_attachments case):
nearly every resource id column is UUID on PG, so a malformed id in ANY
/{resource}/{id} path raised 'invalid input syntax' and surfaced as a 500 in
production. SQLite accepts arbitrary text and hid this in dev. Every path id
now goes through helpers.require_uuid first; malformed ids get 400
VALIDATION_ERROR. This test sweeps one endpoint per resource family.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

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


class TestUuidPathParams(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "uuid-path"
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
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Strong-Uuid-Password-2026!"})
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

    def _expect_400(self, resp) -> None:
        self.assertEqual(resp.status_code, 400, f"{resp.request.method} {resp.request.url.path}: {resp.text}")
        self.assertEqual(resp.json()["error"]["code"], "VALIDATION_ERROR")

    def test_malformed_path_ids_rejected(self) -> None:
        c = self.client
        h = self.headers
        # GET endpoints (no body needed)
        for url in (
            f"/api/v1/projects/{BAD}",
            f"/api/v1/tasks/{BAD}",
            f"/api/v1/skills/{BAD}",
            f"/api/v1/skills/{BAD}/versions",
            f"/api/v1/skills/{BAD}/runs",
            f"/api/v1/documents/{BAD}",
            f"/api/v1/conversations/{BAD}/messages",
        ):
            self._expect_400(c.get(url, headers=h))
        # DELETE endpoints
        for url in (
            f"/api/v1/contacts/{BAD}",
            f"/api/v1/documents/{BAD}",
            f"/api/v1/integrations/{BAD}",
            f"/api/v1/skills/{BAD}",
            f"/api/v1/memory/items/{BAD}",
            f"/api/v1/conversations/{BAD}",
            f"/api/v1/soc/assets/{BAD}",
        ):
            self._expect_400(c.delete(url, headers=h))
        # POST endpoints with no required body
        self._expect_400(c.post(f"/api/v1/notifications/{BAD}/read", headers=h))
        self._expect_400(c.post(f"/api/v1/integrations/{BAD}/revoke", headers=h))
        self._expect_400(c.post(f"/api/v1/conversations/{BAD}/read", headers=h))
        self._expect_400(c.post(f"/api/v1/admin/invites/{BAD}/revoke", headers=h))

    def test_malformed_path_ids_with_body_rejected(self) -> None:
        c = self.client
        h = self.headers
        # Body-carrying endpoints: FastAPI validates the body first, so send a
        # minimally valid one and require the id check to fire.
        self._expect_400(c.patch(f"/api/v1/projects/{BAD}", json={"name": "x"}, headers=h))
        self._expect_400(c.patch(f"/api/v1/contacts/{BAD}", json={"name": "x"}, headers=h))
        self._expect_400(c.patch(f"/api/v1/conversations/{BAD}", json={"title": "x"}, headers=h))
        self._expect_400(c.post(f"/api/v1/tasks/{BAD}/cancel", json={"reason": "x"}, headers=h))
        self._expect_400(c.post(f"/api/v1/tasks/{BAD}/retry", headers=h))
        self._expect_400(c.post(f"/api/v1/approvals/{BAD}/decision", json={"decision": "approved", "reason": "x"}, headers=h))
        self._expect_400(c.post(f"/api/v1/memory/items/{BAD}/approve", json={"decision": "active"}, headers=h))
        self._expect_400(c.post(f"/api/v1/agents/definitions/{BAD}/approve", json={"version": 1}, headers=h))
        self._expect_400(c.post(f"/api/v1/agents/instances/{BAD}/stop", json={"graceful": True}, headers=h))
        self._expect_400(c.post(f"/api/v1/skills/{BAD}/activate", headers=h))
        self._expect_400(c.post(f"/api/v1/skills/{BAD}/test", headers=h))
        self._expect_400(c.post(f"/api/v1/skills/{BAD}/publish", headers=h))
        self._expect_400(c.post(f"/api/v1/skills/{BAD}/execute", json={"inputs": {}}, headers=h))
        self._expect_400(c.patch(f"/api/v1/soc/incidents/{BAD}/status", json={"status": "triaged"}, headers=h))
        self._expect_400(c.post(f"/api/v1/soc/responses/{BAD}/execute", headers=h))
        self._expect_400(c.patch(f"/api/v1/skills/{BAD}", json={"approval_status": "disabled"}, headers=h))
        self._expect_400(c.patch(f"/api/v1/memory/items/{BAD}", json={"content": "x"}, headers=h))
        self._expect_400(c.post(f"/api/v1/soc/incidents/{BAD}/propose-response", json={"action_type": "revoke_sessions", "target_ref": "user:1", "reason": "testing"}, headers=h))


if __name__ == "__main__":
    unittest.main()
