"""Project description had no max_length on create or update: megabytes of text
could be stored and returned in every project list. Capped at 5000 chars."""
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

from contracts import ProjectCreateRequest, ProjectUpdateRequest  # noqa: E402


class TestProjectDescriptionCap(unittest.TestCase):
    def test_create_description_capped(self) -> None:
        ProjectCreateRequest(key="ok-proj", name="OK", description="x" * 5000)
        with self.assertRaises(ValidationError):
            ProjectCreateRequest(key="ok-proj", name="OK", description="x" * 5001)

    def test_update_description_capped(self) -> None:
        ProjectUpdateRequest(description="x" * 5000)
        with self.assertRaises(ValidationError):
            ProjectUpdateRequest(description="x" * 5001)


if __name__ == "__main__":
    unittest.main()
