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
from worker.sandbox_limits_audit import audit_command, audit_manifest_limits  # noqa: E402
from worker.skill_sandbox import build_gvisor_command  # noqa: E402


class TestAudit(unittest.TestCase):
    def test_shipped_command_passes(self):
        self.assertEqual(audit_command(build_gvisor_command(image="img", workdir="/w")), [])

    def test_weakened_command_fails(self):
        cmd = build_gvisor_command(image="img", workdir="/w")
        cmd = [c for c in cmd if c != "--read-only"] + ["--privileged", "--volume=/data:/d"]
        out = "\n".join(audit_command(cmd))
        self.assertIn("--read-only", out)
        self.assertIn("--privileged", out)
        self.assertIn("writable volume", out)

    def test_resource_ceiling(self):
        cmd = build_gvisor_command(image="img", workdir="/w", memory_mb=4096, cpus=8, pids_limit=1000)
        self.assertEqual(len(audit_command(cmd)), 3)

    def test_manifest_limits(self):
        self.assertEqual(audit_manifest_limits({"timeout": 30, "execution_policy": {}}), [])
        self.assertEqual(len(audit_manifest_limits({"timeout": 999, "execution_policy": {"max_memory_mb": 9999, "max_cpu": 9}})), 3)


if __name__ == "__main__":
    unittest.main()
