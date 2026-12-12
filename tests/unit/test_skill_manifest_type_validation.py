from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from worker.skill_sandbox import SkillSandboxRunner, validate_skill_manifest  # noqa: E402


def _manifest(**over):
    m = {
        "skill_id": "s", "name": "n", "version": "1", "description": "d", "inputs": {}, "outputs": {},
        "permissions": [], "allowed_tools": ["knowledge_search"], "model_policy": {}, "budget_limits": {"max_cost_usd": 0.1},
        "timeout": 10, "execution_policy": {"egress_allowlist": ["example.com"], "steps": []},
    }
    m.update(over)
    return m


class TestManifestTypes(unittest.TestCase):
    def test_valid_manifest_passes(self):
        self.assertEqual(validate_skill_manifest(_manifest()), [])

    def test_bad_types_are_validation_errors_not_crashes(self):
        cases = [
            {"budget_limits": "cheap"},
            {"budget_limits": {"max_cost_usd": "abc"}},
            {"budget_limits": {"max_cost_usd": -1}},
            {"execution_policy": {"egress_allowlist": "example.com"}},
            {"execution_policy": {"egress_allowlist": [1, 2]}},
            {"execution_policy": {"steps": {"tool": "x"}}},
        ]
        for over in cases:
            self.assertTrue(validate_skill_manifest(_manifest(**over)), over)

    def test_execute_skill_returns_error_result_instead_of_raising(self):
        res = SkillSandboxRunner().execute_skill(tenant_id="t", manifest=_manifest(budget_limits={"max_cost_usd": "abc"}), inputs={})
        self.assertFalse(res.ok)
        self.assertIn("max_cost_usd", res.error)


if __name__ == "__main__":
    unittest.main()
