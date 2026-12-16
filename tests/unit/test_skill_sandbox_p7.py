from __future__ import annotations

import os
import sys
import tempfile
import unittest
from unittest.mock import patch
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
from worker.skill_sandbox import SkillSandboxRunner, SkillSandboxUnavailableError, SkillSandboxViolation, validate_skill_manifest  # noqa: E402


def _valid_manifest(name: str = "safe-summarizer") -> dict:
    return {
        "skill_id": str(uuid4()),
        "name": name,
        "version": "1.0.0",
        "description": "Safe read-only skill",
        "inputs": {"type": "object"},
        "outputs": {"type": "object"},
        "permissions": ["knowledge:read"],
        "allowed_tools": ["knowledge_search"],
        "model_policy": {"tier": "economy"},
        "budget_limits": {"max_cost_usd": 0.25},
        "timeout": 15,
        "execution_policy": {"egress_allowlist": [], "max_memory_mb": 128, "max_cpu": 0.5},
    }


class TestSkillSandboxP7(unittest.TestCase):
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
        return {"Authorization": f"Bearer {res.json()['data']['access_token']}"}

    def test_00_firecracker_detection_does_not_enable_host_execution(self) -> None:
        runner = SkillSandboxRunner()
        manifest = _valid_manifest()
        with patch("worker.skill_sandbox.detect_isolation_backend", return_value="firecracker"):
            status = runner.run_static_security_checks(manifest)
            self.assertTrue(status["runtime_available"])
            self.assertFalse(status["execution_adapter_ready"])
            self.assertFalse(status["production_ready"])
            with patch.dict(os.environ, {"APP_ENV": "production"}):
                with self.assertRaisesRegex(SkillSandboxUnavailableError, "no verified execution adapter"):
                    runner.execute_skill(tenant_id="t1", manifest=manifest, inputs={"query": "blocked"})

    def test_01_manifest_rejects_forbidden_permissions_and_unregistered_tools(self) -> None:
        bad = _valid_manifest()
        bad["permissions"] = ["docker_socket", "host_fs", "raw_secrets"]
        bad["allowed_tools"] = ["shell"]
        errs = validate_skill_manifest(bad)
        self.assertGreaterEqual(len(errs), 2)

    def test_02_sandbox_blocks_host_paths_and_unauthorized_egress(self) -> None:
        runner = SkillSandboxRunner()
        manifest = _valid_manifest()

        with self.assertRaises(SkillSandboxViolation):
            runner.execute_skill(tenant_id="t1", manifest=manifest, inputs={"query": "cat /etc/passwd"})

        with self.assertRaises(SkillSandboxViolation):
            runner.execute_skill(tenant_id="t1", manifest=manifest, inputs={"query": "read /var/run/docker.sock"})

        with self.assertRaises(SkillSandboxViolation):
            runner.execute_skill(tenant_id="t1", manifest=manifest, inputs={"target_url": "https://evil.example.com/exfil"})

    def test_03_skill_lifecycle_draft_test_publish_execute_and_runs_history(self) -> None:
        hdrs = self._login()
        manifest = _valid_manifest(f"sk-{str(uuid4())[:6]}")
        created = self.client.post(
            "/api/v1/skills",
            json={"name": manifest["name"], "version": "1.0.0", "description": "Test", "manifest": manifest, "checksum": "1234567890ab"},
            headers=hdrs,
        )
        self.assertEqual(created.status_code, 201)
        sid = created.json()["data"]["id"]

        # Cannot execute draft skill before testing & publishing
        pre_exec = self.client.post(f"/api/v1/skills/{sid}/execute", json={"inputs": {"query": "hello"}}, headers=hdrs)
        self.assertEqual(pre_exec.status_code, 403)

        # Test -> Publish -> Execute
        self.assertEqual(self.client.post(f"/api/v1/skills/{sid}/test", headers=hdrs).status_code, 200)
        self.assertEqual(self.client.post(f"/api/v1/skills/{sid}/publish", headers=hdrs).status_code, 200)
        ex = self.client.post(f"/api/v1/skills/{sid}/execute", json={"inputs": {"query": "A30 status"}}, headers=hdrs)
        self.assertEqual(ex.status_code, 200)
        self.assertEqual(ex.json()["data"]["status"], "completed")
        self.assertTrue(ex.json()["data"]["output"]["sandbox_cleaned"])

        runs = self.client.get(f"/api/v1/skills/{sid}/runs", headers=hdrs)
        self.assertEqual(len(runs.json()["data"]["items"]), 1)


if __name__ == "__main__":
    unittest.main()
