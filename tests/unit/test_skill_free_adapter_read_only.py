"""The free gateway_mediated adapter runs read-only tools only (side_effect tools are refused up front)."""
from __future__ import annotations

import os
import sys
import unittest
from uuid import uuid4
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from worker.skill_sandbox import SkillSandboxRunner, SkillSandboxViolation  # noqa: E402


class InertGateway:
    """Test double: records calls, performs nothing."""

    def __init__(self):
        self.calls = []

    def list_tools(self):
        return [{"name": "knowledge_search", "side_effect": False}, {"name": "external_notify", "side_effect": True}]

    def execute(self, tool_name, payload, **kw):
        self.calls.append(tool_name)
        raise AssertionError("gateway must not be reached")


def _manifest(tool, steps):
    return {
        "skill_id": str(uuid4()), "name": "ro", "version": "1.0.0", "description": "d", "inputs": {"type": "object"},
        "outputs": {"type": "object"}, "permissions": ["knowledge:read"], "allowed_tools": [tool],
        "model_policy": {"tier": "economy"}, "budget_limits": {"max_cost_usd": 0.25}, "timeout": 5,
        "execution_policy": {"egress_allowlist": [], "steps": steps},
    }


ENV = {"APP_ENV": "production", "SKILL_EXEC_ADAPTER": "gateway_mediated", "SKILL_EXEC_ACK_WEAKER_ISOLATION": "1"}


class TestFreeAdapterReadOnly(unittest.TestCase):
    def _run(self, manifest):
        gw = InertGateway()
        with patch.dict(os.environ, ENV):
            SkillSandboxRunner(tool_gateway=gw).execute_skill(tenant_id="t-1", manifest=manifest, inputs={})
        return gw

    def test_side_effect_step_refused_before_gateway(self):
        gw = InertGateway()
        with patch.dict(os.environ, ENV), self.assertRaises(SkillSandboxViolation):
            SkillSandboxRunner(tool_gateway=gw).execute_skill(
                tenant_id="t-1", manifest=_manifest("external_notify", [{"tool": "external_notify", "payload": {}}]), inputs={})
        self.assertEqual(gw.calls, [])

    def test_default_step_with_side_effect_allowed_tool_refused(self):
        with patch.dict(os.environ, ENV), self.assertRaises(SkillSandboxViolation):
            SkillSandboxRunner(tool_gateway=InertGateway()).execute_skill(
                tenant_id="t-1", manifest=_manifest("external_notify", []), inputs={})

    def test_unknown_tool_refused(self):
        with patch.dict(os.environ, ENV), self.assertRaises(SkillSandboxViolation):
            SkillSandboxRunner(tool_gateway=InertGateway()).execute_skill(
                tenant_id="t-1", manifest=_manifest("calculator", [{"tool": "calculator", "payload": {}}]), inputs={})


if __name__ == "__main__":
    unittest.main()
