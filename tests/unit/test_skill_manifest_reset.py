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
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402

_PW = "Strong-Skill-Password-2026!"

_MANIFEST = {
    "skill_id": "skill-manifest-reset",
    "name": "skill-manifest-reset",
    "version": "1.0.0",
    "description": "reset check",
    "inputs": {},
    "outputs": {},
    "permissions": [],
    "allowed_tools": [],
    "model_policy": {},
    "budget_limits": {},
    "timeout": 30,
    "execution_policy": {},
}


class TestSkillManifestReset(unittest.TestCase):
    """PATCHing a published skill's manifest must drop it back to draft so the new
    manifest re-enters the sandbox-test + approval pipeline."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        auth_rate_limiter.reset()
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": "skillreset@example.test", "password": _PW, "display_name": "SR", "tenant_name": "SR WS", "tenant_slug": "skillreset-ws"},
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": "skillreset@example.test", "password": _PW})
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

    def test_manifest_patch_resets_published_skill_to_draft(self):
        created = self.client.post(
            "/api/v1/skills",
            json={"name": "skill-manifest-reset", "version": "1.0.0", "manifest": _MANIFEST, "checksum": "checksum-1"},
            headers=self.headers,
        )
        self.assertEqual(created.status_code, 201, created.text)
        skill_id = created.json()["data"]["id"]

        # Stand in for the full test+publish pipeline.
        with db_session(_TEST_DB_URL) as conn:
            conn.execute("UPDATE skills SET approval_status = 'published' WHERE id = ?", (skill_id,))

        patched = self.client.patch(
            f"/api/v1/skills/{skill_id}",
            json={"manifest": {**_MANIFEST, "description": "changed"}},
            headers=self.headers,
        )
        self.assertEqual(patched.status_code, 200, patched.text)
        self.assertEqual(patched.json()["data"]["approval_status"], "draft")

        # A metadata-only patch keeps the published status.
        with db_session(_TEST_DB_URL) as conn:
            conn.execute("UPDATE skills SET approval_status = 'published' WHERE id = ?", (skill_id,))
        meta = self.client.patch(f"/api/v1/skills/{skill_id}", json={"description": "only text"}, headers=self.headers)
        self.assertEqual(meta.status_code, 200, meta.text)
        self.assertEqual(meta.json()["data"]["approval_status"], "published")


if __name__ == "__main__":
    unittest.main()
