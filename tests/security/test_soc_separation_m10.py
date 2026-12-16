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
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402


class TestSocSeparationM10(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_proposer_cannot_approve_when_flag_on(self) -> None:
        res = self.client.post("/api/v1/auth/session", json={"email": "owner@ai-platform.local", "password": "Admin123!"})
        h = {"Authorization": f"Bearer {res.json()['data']['access_token']}"}
        asset = self.client.post("/api/v1/soc/assets", json={"asset_type": "application", "identifier": "sod.a30.local", "display_name": "SoD", "authorization_proof": "Owner Authorization #1", "authorized_until": "2030-01-01T00:00:00Z"}, headers=h).json()["data"]["id"]
        self.client.post("/api/v1/soc/events", json={"asset_id": asset, "source": "api_gateway", "event_type": "auth_fail", "raw_summary": "Repeated invalid credentials"}, headers=h)
        inc = self.client.post("/api/v1/soc/incidents", json={"asset_id": asset, "title": "SoD incident"}, headers=h).json()["data"]["id"]
        prop = self.client.post(f"/api/v1/soc/incidents/{inc}/propose-response", json={"action_type": "revoke_sessions", "target_ref": "s-1", "reason": "contain"}, headers=h)
        app_id = prop.json()["data"]["approval_id"]
        os.environ["A30_SOC_SEPARATE_AUDITOR"] = "true"
        try:
            denied = self.client.post(f"/api/v1/approvals/{app_id}/decision", json={"decision": "approved", "reason": "self"}, headers=h)
            self.assertEqual(denied.status_code, 403)
        finally:
            os.environ.pop("A30_SOC_SEPARATE_AUDITOR", None)
        ok = self.client.post(f"/api/v1/approvals/{app_id}/decision", json={"decision": "approved", "reason": "flag off"}, headers=h)
        self.assertEqual(ok.status_code, 200)

    def test_auditor_role_is_read_only(self) -> None:
        from domain import Role
        from policies import ROLE_PERMISSIONS
        perms = ROLE_PERMISSIONS[Role.AUDITOR]
        self.assertIn("audit:read", perms)
        self.assertFalse({p for p in perms if p.endswith((":write", ":approve", ":respond", ":decide"))})


if __name__ == "__main__":
    unittest.main()
