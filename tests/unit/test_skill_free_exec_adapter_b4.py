from __future__ import annotations

import os
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from providers.tool_gateway import ToolExecutionOutcome  # noqa: E402
from worker import skill_sandbox as sb  # noqa: E402
from worker.skill_sandbox import SkillSandboxRunner, SkillSandboxUnavailableError, SkillSandboxViolation  # noqa: E402


def _manifest(steps=None, timeout=5) -> dict:
    return {
        "skill_id": str(uuid4()), "name": "free-exec", "version": "1.0.0", "description": "d",
        "inputs": {"type": "object"}, "outputs": {"type": "object"}, "permissions": ["knowledge:read"],
        "allowed_tools": ["knowledge_search"], "model_policy": {"tier": "economy"},
        "budget_limits": {"max_cost_usd": 0.25}, "timeout": timeout,
        "execution_policy": {"egress_allowlist": [], "steps": steps or []},
    }


class FakeGateway:
    def __init__(self, fn=None):
        self.calls = []
        self.fn = fn

    def list_tools(self):
        return [{"name": "knowledge_search", "side_effect": False}, {"name": "external_notify", "side_effect": True}]

    def execute(self, tool_name, payload, **kw):
        self.calls.append((tool_name, payload, kw))
        if self.fn:
            return self.fn(tool_name, payload, kw)
        return ToolExecutionOutcome(tool_name=tool_name, ok=True, output={"hits": 1})


def _env(**kw):
    base = {"APP_ENV": "production", "SKILL_EXEC_ADAPTER": "gateway_mediated", "SKILL_EXEC_ACK_WEAKER_ISOLATION": "1"}
    base.update(kw)
    return patch.dict(os.environ, base)


class TestFreeExecAdapter(unittest.TestCase):
    def run_skill(self, gw, manifest=None, inputs=None, **kw):
        r = SkillSandboxRunner(tool_gateway=gw)
        return r.execute_skill(tenant_id="tenant-1", manifest=manifest or _manifest(), inputs=inputs or {"query": "q"}, **kw)

    def test_default_off_fails_closed_in_production(self):
        with patch.dict(os.environ, {"APP_ENV": "production"}):
            os.environ.pop("SKILL_EXEC_ADAPTER", None)
            with self.assertRaisesRegex(SkillSandboxUnavailableError, "no verified execution adapter"):
                self.run_skill(FakeGateway())

    def test_unknown_value_fails_closed(self):
        with _env(SKILL_EXEC_ADAPTER="yolo"):
            with self.assertRaises(SkillSandboxUnavailableError):
                self.run_skill(FakeGateway())

    def test_prod_requires_ack(self):
        with _env(SKILL_EXEC_ACK_WEAKER_ISOLATION="0"):
            with self.assertRaisesRegex(SkillSandboxUnavailableError, "ACK_WEAKER"):
                self.run_skill(FakeGateway())

    def test_enabled_runs_through_gateway_only(self):
        gw = FakeGateway()
        with _env():
            res = self.run_skill(gw)
        self.assertTrue(res.ok)
        self.assertEqual(res.sandbox_runtime, "gateway-mediated-free")
        self.assertEqual(len(gw.calls), 1)
        self.assertFalse(gw.calls[0][2]["approval_valid"])
        self.assertEqual(res.output["execution_adapter"], "gateway_mediated")

    def test_static_checks_report_ready_but_never_production_ready(self):
        with _env():
            st = SkillSandboxRunner(tool_gateway=FakeGateway()).run_static_security_checks(_manifest())
        self.assertTrue(st["execution_adapter_ready"])
        self.assertFalse(st["production_ready"])

    def test_unregistered_tool_blocked_before_execution(self):
        m = _manifest()
        m["allowed_tools"] = ["shell_exec"]
        gw = FakeGateway()
        with _env():
            res = self.run_skill(gw, manifest=m)
        self.assertFalse(res.ok)
        self.assertEqual(gw.calls, [])

    def test_escape_attempts_host_paths_and_egress(self):
        with _env():
            with self.assertRaises(SkillSandboxViolation):
                self.run_skill(FakeGateway(), inputs={"query": "cat /etc/passwd"})
            with self.assertRaises(SkillSandboxViolation):
                self.run_skill(FakeGateway(), manifest=_manifest([{"tool": "knowledge_search", "payload": {"query": "/var/run/docker.sock"}}]))
            with self.assertRaises(SkillSandboxViolation):
                self.run_skill(FakeGateway(), manifest=_manifest([{"tool": "knowledge_search", "payload": {"target_url": "https://evil.example/x"}}]))

    def test_timeout_is_enforced_on_hung_tool(self):
        def hang(*a):
            time.sleep(3)
            return ToolExecutionOutcome(tool_name="knowledge_search", ok=True, output={})
        m = _manifest(timeout=1)
        with _env():
            t0 = time.monotonic()
            res = self.run_skill(FakeGateway(hang), manifest=m)
        self.assertLess(time.monotonic() - t0, 2.5)
        self.assertFalse(res.ok)
        self.assertIn("timed out", res.error)

    def test_memory_bombs_rejected(self):
        with _env():
            with self.assertRaises(SkillSandboxViolation):
                self.run_skill(FakeGateway(), inputs={"query": "A" * (sb.MAX_INPUT_BYTES + 1)})
            with self.assertRaises(SkillSandboxViolation):
                self.run_skill(FakeGateway(), manifest=_manifest([{"tool": "knowledge_search", "payload": {"query": "A" * (sb.MAX_PAYLOAD_BYTES + 1)}}]))
            steps = [{"tool": "knowledge_search", "payload": {"query": "x"}}] * (sb.MAX_STEPS_HARD_CAP + 1)
            with self.assertRaises(SkillSandboxViolation):
                self.run_skill(FakeGateway(), manifest=_manifest(steps))
            big = lambda *a: ToolExecutionOutcome(tool_name="knowledge_search", ok=True, output={"b": "A" * (sb.MAX_OUTPUT_BYTES + 10)})
            res = self.run_skill(FakeGateway(big))
            self.assertFalse(res.ok)
            self.assertIn("size limit", res.error)

    def test_gateway_crash_is_contained_without_leaking_details(self):
        def boom(*a):
            raise RuntimeError("secret-internal-detail")
        with _env():
            res = self.run_skill(FakeGateway(boom))
        self.assertFalse(res.ok)
        self.assertNotIn("secret-internal-detail", res.error)

    def test_side_effect_tool_still_needs_approval(self):
        gw = FakeGateway(lambda *a: ToolExecutionOutcome(tool_name="x", ok=False, output={}, error="Explicit user approval required for side-effect tool", requires_approval=True))
        with _env():
            res = self.run_skill(gw)
        self.assertFalse(res.ok)
        self.assertIn("approval", res.error)
        self.assertFalse(gw.calls[0][2]["approval_valid"])


if __name__ == "__main__":
    unittest.main()
