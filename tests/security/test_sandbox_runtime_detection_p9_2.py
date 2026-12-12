from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from worker.skill_sandbox import (
    SkillSandboxRunner,
    SkillSandboxUnavailableError,
    detect_isolation_backend,
)


class TestSandboxRuntimeDetectionP92(unittest.TestCase):
    @patch.dict(os.environ, {"SKILL_SANDBOX_BACKEND": "gvisor"})
    @patch("worker.skill_sandbox.shutil.which", return_value=None)
    def test_environment_override_does_not_claim_runtime(self, _which) -> None:
        self.assertEqual(detect_isolation_backend(), "none")

    @patch.dict(os.environ, {"SKILL_SANDBOX_BACKEND": "firecracker"})
    @patch("worker.skill_sandbox.shutil.which", return_value=None)
    def test_firecracker_override_does_not_claim_runtime(self, _which) -> None:
        self.assertEqual(detect_isolation_backend(), "none")

    @patch.dict(os.environ, {"APP_ENV": "production", "SKILL_SANDBOX_BACKEND": "gvisor"})
    @patch("worker.skill_sandbox.detect_isolation_backend", return_value="gvisor")
    def test_production_execution_fails_closed_even_when_runtime_exists(self, _detect) -> None:
        runner = SkillSandboxRunner.__new__(SkillSandboxRunner)
        runner.tool_gateway = object()
        with self.assertRaises(SkillSandboxUnavailableError):
            runner.execute_skill(tenant_id="tenant-1", manifest={}, inputs={})


if __name__ == "__main__":
    unittest.main()
