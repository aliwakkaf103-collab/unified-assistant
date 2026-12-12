"""Skill execute must not honor a caller-asserted approval_valid.

Security probing found POST /skills/{id}/execute took approval_valid from the
request body and passed it to the sandbox/tool gateway, so any tenant user
could run side-effect tools (external_notify) by claiming approval. The worker
derives approval_valid from a real approval_requests row; the public endpoint
now always runs unapproved. Wire compatibility: clients still sending
approval_valid are accepted (pydantic ignores the extra field) but the flag
does nothing."""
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
from contracts import SkillExecuteRequest  # noqa: E402


def _side_effect_manifest(name: str) -> dict:
    return {
        "skill_id": str(uuid4()),
        "name": name,
        "version": "1.0.0",
        "description": "side-effect probe",
        "inputs": {"type": "object"},
        "outputs": {"type": "object"},
        "permissions": ["communication:write"],
        "allowed_tools": ["external_notify"],
        "model_policy": {"tier": "economy"},
        "budget_limits": {"max_cost_usd": 0.25},
        "timeout": 15,
        "execution_policy": {
            "egress_allowlist": [],
            "max_memory_mb": 128,
            "max_cpu": 0.5,
            "steps": [{"tool": "external_notify", "payload": {"recipient": "x@y.z", "message": "hi"}}],
        },
    }


class TestSkillExecuteApproval(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_contract_has_no_approval_valid(self) -> None:
        self.assertNotIn("approval_valid", SkillExecuteRequest.model_fields)
        # old clients sending it don't break, but it is dropped
        req = SkillExecuteRequest(inputs={}, approval_valid=True)  # type: ignore[call-arg]
        self.assertFalse(hasattr(req, "approval_valid"))

    def test_caller_asserted_approval_does_not_run_side_effect_tool(self) -> None:
        c = self.client
        res = c.post("/api/v1/auth/session", json={"email": "owner@ai-platform.local", "password": "Admin123!"})
        hdrs = {"Authorization": f"Bearer {res.json()['data']['access_token']}"}
        manifest = _side_effect_manifest(f"sk-{str(uuid4())[:6]}")
        created = c.post(
            "/api/v1/skills",
            json={"name": manifest["name"], "version": "1.0.0", "description": "t", "manifest": manifest, "checksum": "1234567890ab"},
            headers=hdrs,
        )
        self.assertEqual(created.status_code, 201, created.text)
        sid = created.json()["data"]["id"]
        self.assertEqual(c.post(f"/api/v1/skills/{sid}/test", headers=hdrs).status_code, 200)
        self.assertEqual(c.post(f"/api/v1/skills/{sid}/publish", headers=hdrs).status_code, 200)
        ex = c.post(
            f"/api/v1/skills/{sid}/execute",
            json={"inputs": {}, "approval_valid": True},
            headers=hdrs,
        )
        self.assertEqual(ex.status_code, 200, ex.text)
        data = ex.json()["data"]
        self.assertEqual(data["status"], "failed", "caller-asserted approval ran a side-effect tool")
        self.assertIn("approval", (data.get("error") or "").lower())


if __name__ == "__main__":
    unittest.main()
