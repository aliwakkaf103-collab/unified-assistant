"""M7: effective policy of a registry definition is clamped to the platform ceilings."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from worker.agents import AGENT_CATALOG, resolve_effective_policy  # noqa: E402


class ResolveEffectivePolicy(unittest.TestCase):
    def test_values_above_ceiling_are_clamped_and_reported(self):
        eff = resolve_effective_policy(["calculator"], {"max_steps": 99, "max_cost_usd": 50, "timeout_seconds": 9999})
        self.assertEqual(eff["max_steps"], max(a.max_steps for a in AGENT_CATALOG.values()))
        self.assertEqual(eff["max_cost_usd"], 2.0)
        self.assertEqual(eff["timeout_seconds"], 60.0)
        self.assertEqual(len([c for c in eff["clamped"] if "above ceiling" in c]), 3)

    def test_unknown_tools_and_agents_are_dropped(self):
        eff = resolve_effective_policy(["calculator", "shell_exec"], {"can_handoff_to": ["research", "ghost"]})
        self.assertEqual(eff["allowed_tools"], ["calculator"])
        self.assertEqual(eff["can_handoff_to"], ["research"])
        self.assertTrue(any("shell_exec" in c for c in eff["clamped"]))
        self.assertTrue(any("unknown agents" in c for c in eff["clamped"]))

    def test_garbage_input_falls_back_to_safe_defaults(self):
        eff = resolve_effective_policy("nope", {"max_steps": "x", "max_cost_usd": -1})
        self.assertEqual((eff["max_steps"], eff["max_cost_usd"], eff["allowed_tools"]), (3, 0.5, []))
        self.assertEqual(len(eff["clamped"]), 2)

    def test_within_ceiling_is_kept_without_notes(self):
        eff = resolve_effective_policy(["knowledge_search"], {"max_steps": 2, "max_cost_usd": 0.25, "timeout_seconds": 10})
        self.assertEqual((eff["max_steps"], eff["max_cost_usd"], eff["timeout_seconds"], eff["clamped"]), (2, 0.25, 10.0, []))


if __name__ == "__main__":
    unittest.main()
