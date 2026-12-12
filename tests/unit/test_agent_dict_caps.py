"""AgentDefinition profile/policies dicts were unbounded (stored verbatim as
JSON); capabilities list was unbounded. Bounded like task inputs."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from pydantic import ValidationError  # noqa: E402

from contracts import AgentDefinitionCreateRequest  # noqa: E402

BASE = {"project_id": "p", "key": "ag", "name": "Agent"}


class TestAgentDictCaps(unittest.TestCase):
    def test_huge_profile_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            AgentDefinitionCreateRequest(**BASE, profile={"blob": "x" * 70000})

    def test_huge_policies_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            AgentDefinitionCreateRequest(**BASE, policies={"blob": "x" * 70000})

    def test_capabilities_list_capped(self) -> None:
        AgentDefinitionCreateRequest(**BASE, capabilities=["code"] * 50)
        with self.assertRaises(ValidationError):
            AgentDefinitionCreateRequest(**BASE, capabilities=["code"] * 51)

    def test_normal_accepted(self) -> None:
        req = AgentDefinitionCreateRequest(**BASE, profile={"role": "researcher"}, capabilities=["research"])
        self.assertEqual(req.profile["role"], "researcher")


if __name__ == "__main__":
    unittest.main()
