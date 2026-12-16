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


class TestDefensiveSecuritySOCP8(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _login(self, email: str, password: str) -> dict[str, str]:
        res = self.client.post("/api/v1/auth/session", json={"email": email, "password": password})
        self.assertEqual(res.status_code, 200)
        return {"Authorization": f"Bearer {res.json()['data']['access_token']}"}

    def test_01_asset_requires_proof_and_stops_when_expired(self) -> None:
        hdrs = self._login("owner@ai-platform.local", "Admin123!")

        # Missing authorization_proof -> 422
        bad = self.client.post(
            "/api/v1/soc/assets",
            json={"asset_type": "domain", "identifier": "unauth.local", "display_name": "Unauth", "authorization_proof": "", "authorized_until": "2030-01-01T00:00:00Z"},
            headers=hdrs,
        )
        self.assertEqual(bad.status_code, 422)

        # Expired authorization -> auto-expired & blocked on event ingestion
        exp = self.client.post(
            "/api/v1/soc/assets",
            json={"asset_type": "server", "identifier": "old-srv.local", "display_name": "Old Server", "authorization_proof": "Owner Signed Memo #12", "authorized_until": "2020-01-01T00:00:00Z"},
            headers=hdrs,
        )
        self.assertEqual(exp.status_code, 201)
        exp_id = exp.json()["data"]["id"]

        ev_exp = self.client.post(
            "/api/v1/soc/events",
            json={"asset_id": exp_id, "source": "auth", "event_type": "auth_fail", "raw_summary": "Failed SSH login"},
            headers=hdrs,
        )
        self.assertEqual(ev_exp.status_code, 403)

    def test_02_detection_mitre_correlation_approval_gated_response_and_isolation(self) -> None:
        owner_hdrs = self._login("owner@ai-platform.local", "Admin123!")
        acme_hdrs = self._login("user@acme.local", "Acme123!")

        asset = self.client.post(
            "/api/v1/soc/assets",
            json={"asset_type": "application", "identifier": "api.a30.local", "display_name": "A30 Core API", "authorization_proof": "Owner Authorization #2026-01", "authorized_until": "2030-01-01T00:00:00Z"},
            headers=owner_hdrs,
        )
        self.assertEqual(asset.status_code, 201)
        aid = asset.json()["data"]["id"]

        # Ingest brute-force events
        ev1 = self.client.post(
            "/api/v1/soc/events",
            json={"asset_id": aid, "source": "api_gateway", "event_type": "auth_fail", "raw_summary": "Repeated invalid credentials from 10.0.0.5"},
            headers=owner_hdrs,
        )
        self.assertEqual(ev1.status_code, 201)
        self.assertEqual(ev1.json()["data"]["mitre_technique"], "T1110 Brute Force")

        # Correlate into an incident
        inc = self.client.post(
            "/api/v1/soc/incidents",
            json={"asset_id": aid, "title": "Brute Force Attempt on A30 Core API"},
            headers=owner_hdrs,
        )
        self.assertEqual(inc.status_code, 201)
        inc_id = inc.json()["data"]["id"]
        self.assertIn(ev1.json()["data"]["id"], inc.json()["data"]["evidence_event_ids"])

        # Propose response -> blocked until human approval!
        prop = self.client.post(
            f"/api/v1/soc/incidents/{inc_id}/propose-response",
            json={"action_type": "revoke_sessions", "target_ref": "session-123", "reason": "Contain brute force"},
            headers=owner_hdrs,
        )
        self.assertEqual(prop.status_code, 201)
        resp_id = prop.json()["data"]["response_id"]
        app_id = prop.json()["data"]["approval_id"]

        pre_exec = self.client.post(f"/api/v1/soc/responses/{resp_id}/execute", headers=owner_hdrs)
        self.assertEqual(pre_exec.status_code, 403)

        # Approve then execute -> 200
        self.assertEqual(
            self.client.post(f"/api/v1/approvals/{app_id}/decision", json={"decision": "approved", "reason": "SOC Lead approved"}, headers=owner_hdrs).status_code,
            200,
        )
        post_exec = self.client.post(f"/api/v1/soc/responses/{resp_id}/execute", headers=owner_hdrs)
        self.assertEqual(post_exec.status_code, 200)
        self.assertEqual(post_exec.json()["data"]["status"], "executed")

        # Cross-tenant isolation: acme cannot see owner's assets or incidents
        self.assertEqual(self.client.get("/api/v1/soc/assets", headers=acme_hdrs).json()["data"]["items"], [])
        self.assertEqual(self.client.get("/api/v1/soc/incidents", headers=acme_hdrs).json()["data"]["items"], [])


if __name__ == "__main__":
    unittest.main()
