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

from contracts import SkillCreateRequest, SkillUpdateRequest  # noqa: E402


class TestSkillFieldBounds(unittest.TestCase):
    def test_create_bounds(self) -> None:
        base = {"name": "sk", "checksum": "abcdefgh"}
        SkillCreateRequest(**base, description="d" * 5000)
        with self.assertRaises(ValidationError):
            SkillCreateRequest(**base, description="d" * 5001)
        with self.assertRaises(ValidationError):
            SkillCreateRequest(**base, manifest={"k": "x" * 70000})

    def test_update_bounds(self) -> None:
        SkillUpdateRequest(description="d" * 5000, changelog="c" * 5000)
        with self.assertRaises(ValidationError):
            SkillUpdateRequest(description="d" * 5001)
        with self.assertRaises(ValidationError):
            SkillUpdateRequest(changelog="c" * 5001)


if __name__ == "__main__":
    unittest.main()
