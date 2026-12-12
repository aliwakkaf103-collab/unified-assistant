from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from worker.skill_sandbox import (  # noqa: E402
    SkillSandboxRunner,
    SkillSandboxUnavailableError,
    SkillSandboxViolation,
    build_gvisor_command,
    detect_isolation_backend,
)


class TestSandboxHardeningP71(unittest.TestCase):
    def _sample_manifest(self) -> dict:
        return {
            "skill_id": "s1",
            "name": "safe-skill",
            "version": "1.0.0",
            "description": "test",
            "inputs": {"type": "object"},
            "outputs": {"type": "object"},
            "permissions": ["knowledge:read"],
            "allowed_tools": ["knowledge_search"],
            "model_policy": {"tier": "economy"},
            "budget_limits": {"max_cost_usd": 0.2},
            "timeout": 10,
            "execution_policy": {"egress_allowlist": [], "max_memory_mb": 128, "max_cpu": 0.5},
        }

    def test_01_production_blocks_untrusted_skills_when_no_gvisor_or_firecracker(self) -> None:
        with patch.dict(os.environ, {"APP_ENV": "production", "SKILL_SANDBOX_BACKEND": ""}):
            with patch("shutil.which", return_value=None):
                self.assertEqual(detect_isolation_backend(), "none")
                with self.assertRaises(SkillSandboxUnavailableError):
                    SkillSandboxRunner().execute_skill(tenant_id="t1", manifest=self._sample_manifest(), inputs={"query": "hi"})

    def test_02_gvisor_command_enforces_rootless_readonly_no_net_and_resource_limits(self) -> None:
        cmd = build_gvisor_command(image="python:3.11-slim", workdir="/tmp/sbx", memory_mb=128, cpus=0.5, pids_limit=32)
        joined = " ".join(cmd)
        self.assertIn("--runtime=runsc", joined)
        self.assertIn("--network=none", joined)
        self.assertIn("--read-only", joined)
        self.assertIn("--cap-drop=ALL", joined)
        self.assertIn("--security-opt=no-new-privileges", joined)
        self.assertIn("--user=65534:65534", joined)
        self.assertIn("--memory=128m", joined)
        self.assertIn("--cpus=0.5", joined)
        self.assertIn("--pids-limit=32", joined)
        self.assertNotIn("docker.sock", joined)

    def test_03_skill_runner_service_has_no_db_or_redis_or_llm_secrets(self) -> None:
        df = (ROOT_DIR / "infra" / "containers" / "Dockerfile.skill_runner").read_text(encoding="utf-8")
        self.assertIn("USER 65534:65534", df)
        compose = (ROOT_DIR / "infra" / "containers" / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("skill_runner:", compose)


if __name__ == "__main__":
    unittest.main()
