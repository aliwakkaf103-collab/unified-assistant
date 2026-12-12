"""Tool gateway secret guard scans nested payloads, not just top-level values.

Found 2026-12-03: the guard iterated payload.values() and only tested strings
at the top level. Built-in tools declare flat string schemas, so the gap is
latent today, but any tool whose schema allows an object/array property (the
registry accepts arbitrary schemas, and skill-manifest steps feed this path)
would let a nested secret like {"opts": {"headers": ["Bearer ghp_..."]}} reach
the handler. The scan now walks nested structures (bounded depth/leaves).
Fake tokens are assembled at runtime so this file holds no real-looking secret.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from domain import RiskLevel  # noqa: E402
from providers.tool_gateway import ProductionToolGateway, ToolDefinition, _payload_strings  # noqa: E402

GH = "gh" + "p_" + "A1b2C3d4E5" * 4


def _gateway_with_object_tool() -> ProductionToolGateway:
    gw = ProductionToolGateway()
    gw.register(
        ToolDefinition(
            name="obj_tool",
            description="test tool accepting an object property",
            input_schema={
                "type": "object",
                "required": ["opts"],
                "additionalProperties": False,
                "properties": {"opts": {"type": "object"}},
            },
            output_schema={"type": "object"},
            side_effect=False,
            risk_level=RiskLevel.LOW,
            handler=lambda p: {"echo": p["opts"]},
        )
    )
    return gw


class TestNestedSecretGuard(unittest.TestCase):
    def setUp(self) -> None:
        self.gw = _gateway_with_object_tool()

    def _run(self, payload: dict):
        return self.gw.execute("obj_tool", payload, tenant_id="t1", allowed_tools={"obj_tool"})

    def test_nested_dict_secret_blocked(self):
        out = self._run({"opts": {"token": GH}})
        self.assertFalse(out.ok, "nested dict secret bypassed the guard")
        self.assertIn("secret", out.error.lower())

    def test_nested_list_secret_blocked(self):
        out = self._run({"opts": {"headers": ["Accept: *", GH]}})
        self.assertFalse(out.ok, "nested list secret bypassed the guard")
        self.assertIn("secret", out.error.lower())

    def test_secret_in_key_blocked(self):
        out = self._run({"opts": {GH: "x"}})
        self.assertFalse(out.ok, "secret in a dict key bypassed the guard")

    def test_clean_nested_payload_passes(self):
        out = self._run({"opts": {"filters": ["a", "b"], "limit": 3}})
        self.assertTrue(out.ok, out.error)

    def test_payload_strings_depth_bounded(self):
        deep = cur = {}
        for _ in range(30):
            cur["x"] = {}
            cur = cur["x"]
        cur["leaf"] = GH
        # beyond depth 8 the walker stops; the point is it terminates fast
        self.assertIsInstance(list(_payload_strings(deep)), list)


if __name__ == "__main__":
    unittest.main()
