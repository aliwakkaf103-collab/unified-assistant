from __future__ import annotations

import os
import sys
import tempfile
import unittest
from uuid import uuid4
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


def _valid_manifest(name: str) -> dict:
    return {
        "skill_id": name,
        "name": name,
        "version": "1.0.0",
        "description": "t",
        "inputs": {},
        "outputs": {},
        "permissions": [],
        "allowed_tools": [],
        "model_policy": {},
        "budget_limits": {},
        "timeout": 30,
        "execution_policy": {},
    }


class TestCreateSkillManifest(ApiCase):
    SLUG = "skcreateval"

    def test_invalid_manifest_is_rejected_on_create(self) -> None:
        name = f"sk-{str(uuid4())[:6]}"
        bad = _valid_manifest(name)
        bad["timeout"] = 9999  # outside the 1..120 sandbox bound
        r = self.client.post(
            "/api/v1/skills",
            json={"name": name, "version": "1.0.0", "manifest": bad, "checksum": "1234567890ab"},
            headers=self.headers,
        )
        self.assertEqual(r.status_code, 400, r.text)
        self.assertEqual(r.json()["error"]["code"], "VALIDATION_ERROR")

    def test_forbidden_permission_is_rejected_on_create(self) -> None:
        name = f"sk-{str(uuid4())[:6]}"
        bad = _valid_manifest(name)
        bad["permissions"] = ["host_fs"]
        r = self.client.post(
            "/api/v1/skills",
            json={"name": name, "version": "1.0.0", "manifest": bad, "checksum": "1234567890ab"},
            headers=self.headers,
        )
        self.assertEqual(r.status_code, 400, r.text)
        self.assertEqual(r.json()["error"]["code"], "VALIDATION_ERROR")

    def test_valid_manifest_and_empty_manifest_still_create(self) -> None:
        name = f"sk-{str(uuid4())[:6]}"
        r = self.client.post(
            "/api/v1/skills",
            json={"name": name, "version": "1.0.0", "manifest": _valid_manifest(name), "checksum": "1234567890ab"},
            headers=self.headers,
        )
        self.assertEqual(r.status_code, 201, r.text)
        r = self.client.post(
            "/api/v1/skills",
            json={"name": f"sk-{str(uuid4())[:6]}", "checksum": "1234567890ab"},
            headers=self.headers,
        )
        self.assertEqual(r.status_code, 201, r.text)


if __name__ == "__main__":
    unittest.main()
