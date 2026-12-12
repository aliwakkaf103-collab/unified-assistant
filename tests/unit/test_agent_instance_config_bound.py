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

from contracts import AgentInstanceCreateRequest  # noqa: E402


class TestAgentInstanceConfigBound(unittest.TestCase):
    def test_config_size(self) -> None:
        AgentInstanceCreateRequest(definition_id="d", config={"k": "x" * 1000})
        with self.assertRaises(ValidationError):
            AgentInstanceCreateRequest(definition_id="d", config={"k": "x" * 70000})


if __name__ == "__main__":
    unittest.main()
