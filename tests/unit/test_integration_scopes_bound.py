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

from contracts import IntegrationCreateRequest  # noqa: E402


class TestIntegrationScopesBound(unittest.TestCase):
    def test_bounds(self) -> None:
        base = {"provider": "custom", "name": "n", "credential_ref": "vault://x"}
        IntegrationCreateRequest(**base, scopes=["s"] * 50)
        IntegrationCreateRequest(**base, scopes=["s" * 200])
        with self.assertRaises(ValidationError):
            IntegrationCreateRequest(**base, scopes=["s"] * 51)
        with self.assertRaises(ValidationError):
            IntegrationCreateRequest(**base, scopes=["s" * 201])


if __name__ == "__main__":
    unittest.main()
