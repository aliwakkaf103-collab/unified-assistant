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
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"

from fastapi.routing import APIRoute  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402


class TestOpenAPIContractAndEndpointsP13(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _login(self) -> dict[str, str]:
        res = self.client.post("/api/v1/auth/session", json={"email": "owner@ai-platform.local", "password": "Admin123!"})
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertIn("data", body)
        self.assertIn("meta", body)
        self.assertEqual(body["meta"]["schema_version"], "1.0")
        return {"Authorization": f"Bearer {body['data']['access_token']}"}

    def test_01_openapi_yaml_exists_and_matches_all_routes(self) -> None:
        yaml_path = ROOT_DIR / "openapi.yaml"
        self.assertTrue(yaml_path.exists(), "openapi.yaml must be generated")
        yaml_text = yaml_path.read_text(encoding="utf-8")
        self.assertIn("openapi: \"3.1.0\"", yaml_text)
        self.assertIn("BearerAuth:", yaml_text)
        self.assertIn("CookieAuth:", yaml_text)
        self.assertIn("CSRFHeader:", yaml_text)
        self.assertIn("ErrorEnvelope:", yaml_text)

        live_schema = app.openapi()
        live_paths = set(live_schema["paths"].keys())
        versioned_routes = [r for r in app.routes if isinstance(r, APIRoute) and r.path.startswith("/api/v1/")]
        hidden = {r.path for r in versioned_routes if not r.include_in_schema}
        fixture_route = "/api/v1/conversations/{conversation_id}/local-draft-review/{review_id}"
        self.assertEqual(hidden, {fixture_route}, "Only the configured local draft fixture is outside the public schema")
        self.assertNotIn(fixture_route, yaml_text)
        app_api_routes = {r.path for r in versioned_routes if r.include_in_schema}
        self.assertEqual(app_api_routes, live_paths)
        for path in app_api_routes:
            self.assertIn(path, yaml_text, f"Route {path} missing from openapi.yaml")

    def test_02_validation_error_uses_error_envelope(self) -> None:
        res = self.client.post("/api/v1/auth/session", json={})
        self.assertEqual(res.status_code, 422)
        body = res.json()
        self.assertEqual(body["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(body["meta"]["schema_version"], "1.0")
        self.assertIn("request_id", body["meta"])

    def test_03_register_and_full_new_p1_3_endpoints(self) -> None:
        # Register new tenant + user
        reg = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "newdev@a30.local",
                "password": "StrongPassword123!",
                "display_name": "New Dev",
                "tenant_name": "Dev Workspace",
                "tenant_slug": f"dev-{str(uuid4())[:6]}",
            },
        )
        self.assertEqual(reg.status_code, 201, reg.text)
        self.assertEqual(reg.json()["data"]["role"], "owner")

        hdrs = self._login()

        # Projects PATCH + DELETE
        proj = self.client.post(
            "/api/v1/projects",
            json={"key": f"p-{str(uuid4())[:6]}", "name": "Temp Proj", "description": ""},
            headers=hdrs,
        )
        self.assertEqual(proj.status_code, 201)
        pid = proj.json()["data"]["id"]
        upd = self.client.patch(f"/api/v1/projects/{pid}", json={"name": "Updated Proj"}, headers=hdrs)
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()["data"]["name"], "Updated Proj")
        dlt = self.client.delete(f"/api/v1/projects/{pid}", headers=hdrs)
        self.assertEqual(dlt.status_code, 200)
        self.assertEqual(dlt.json()["data"]["status"], "deleted")

        # Conversations GET + POST
        list_proj = self.client.get("/api/v1/projects", headers=hdrs).json()["data"]["items"][0]["id"]
        conv = self.client.post("/api/v1/conversations", json={"project_id": list_proj, "title": "اختبار محادثة"}, headers=hdrs)
        self.assertEqual(conv.status_code, 201)
        convs = self.client.get("/api/v1/conversations", headers=hdrs)
        self.assertEqual(convs.status_code, 200)
        self.assertGreaterEqual(len(convs.json()["data"]["items"]), 1)

        # Devices, Documents, Skills, Integrations, Usage, Notifications, Agent definitions
        dev = self.client.post(
            "/api/v1/devices/enroll",
            json={"platform": "android", "device_name": "Galaxy A30", "model": "SM-A305F", "os_version": "11"},
            headers=hdrs,
        )
        self.assertEqual(dev.status_code, 201)
        self.assertEqual(self.client.get("/api/v1/devices", headers=hdrs).status_code, 200)

        doc = self.client.post(
            "/api/v1/documents",
            json={"filename": "spec.pdf", "storage_key": "docs/spec.pdf", "mime_type": "application/pdf", "size_bytes": 1024, "checksum": "abcdef123456"},
            headers=hdrs,
        )
        self.assertEqual(doc.status_code, 201)
        doc_id = doc.json()["data"]["id"]
        self.assertEqual(self.client.get(f"/api/v1/documents/{doc_id}", headers=hdrs).status_code, 200)

        sk = self.client.post(
            "/api/v1/skills",
            json={"name": f"skill-{str(uuid4())[:6]}", "version": "1.0.0", "checksum": "1234567890ab"},
            headers=hdrs,
        )
        self.assertEqual(sk.status_code, 201)
        sk_id = sk.json()["data"]["id"]
        self.assertEqual(self.client.post(f"/api/v1/skills/{sk_id}/activate", headers=hdrs).status_code, 200)

        integ = self.client.post(
            "/api/v1/integrations",
            json={"provider": "gemini", "name": "Gemini API", "credential_ref": "env://GEMINI_API_KEY", "scopes": ["generate"]},
            headers=hdrs,
        )
        self.assertEqual(integ.status_code, 201)
        integ_id = integ.json()["data"]["id"]
        self.assertEqual(self.client.delete(f"/api/v1/integrations/{integ_id}", headers=hdrs).status_code, 200)

        self.assertEqual(self.client.get("/api/v1/agents/definitions", headers=hdrs).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/usage", headers=hdrs).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/notifications", headers=hdrs).status_code, 200)

    def test_04_expired_approval_cannot_be_approved(self) -> None:
        hdrs = self._login()
        proj_id = self.client.get("/api/v1/projects", headers=hdrs).json()["data"]["items"][0]["id"]
        app_id = str(uuid4())
        with db_session() as conn:
            t_row = conn.execute("SELECT tenant_id FROM projects WHERE id = ?", (proj_id,)).fetchone()
            conn.execute(
                """
                INSERT INTO approval_requests
                    (id, tenant_id, project_id, action_type, risk_level, payload, payload_hash, reason, status, expires_at, created_at)
                VALUES (?, ?, ?, 'deploy', 'high', '{}', 'hash', 'expired test', 'pending', '2020-01-01T00:00:00Z', '2020-01-01T00:00:00Z')
                """,
                (app_id, t_row["tenant_id"], proj_id),
            )
        res = self.client.post(
            f"/api/v1/approvals/{app_id}/decision",
            json={"decision": "approved", "reason": "late"},
            headers=hdrs,
        )
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.json()["error"]["code"], "CONFLICT")


if __name__ == "__main__":
    unittest.main()
