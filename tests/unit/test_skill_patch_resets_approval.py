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
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402

_PW = "Strong-Chat-Password-2026!"


class ApiCase(unittest.TestCase):
    SLUG = "b5"

    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        auth_rate_limiter.reset()
        email = f"{cls.SLUG}@example.test"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": _PW, "display_name": "B5", "tenant_name": "B5 WS", "tenant_slug": f"{cls.SLUG}-ws"},
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": email, "password": _PW})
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
from app.db import db_session  # noqa: E402
from worker.skill_foundry import draft_skill  # noqa: E402

_MANIFEST = draft_skill("Edit Me", "desc", wanted_tools=["calculator"])["manifest"]


def make_skill(case, name, status=None, manifest=None):
    body = {"name": name, "checksum": "abcdefgh1"}
    if manifest is not None:
        body["manifest"] = manifest
    r = case.client.post("/api/v1/skills", json=body, headers=case.headers)
    assert r.status_code == 201, r.text
    sid = r.json()["data"]["id"]
    if status:
        me = case.client.get("/api/v1/me", headers=case.headers).json()["data"]
        tid = me["memberships"][0]["tenant_id"]
        with db_session(tenant_id=tid) as conn:
            conn.execute("UPDATE skills SET approval_status = ? WHERE id = ?", (status, sid))
    return sid


class TestSkillPatchResets(ApiCase):
    SLUG = "skillpatch"

    def test_manifest_edit_on_approved_skill_resets_to_draft(self) -> None:
        for st in ("tested", "approved", "published"):
            sid = make_skill(self, f"pr-{st}", st)
            r = self.client.patch(f"/api/v1/skills/{sid}", json={"manifest": _MANIFEST}, headers=self.headers)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.json()["data"]["approval_status"], "draft", st)

    def test_description_only_edit_keeps_status(self) -> None:
        sid = make_skill(self, "pr-desc", "approved")
        r = self.client.patch(f"/api/v1/skills/{sid}", json={"description": "d"}, headers=self.headers)
        self.assertEqual(r.json()["data"]["approval_status"], "approved")


if __name__ == "__main__":
    unittest.main()
