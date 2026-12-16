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

from contracts import TaskCreateRequest  # noqa: E402


class TestTaskListBounds(unittest.TestCase):
    def test_dependencies_and_type_bounded(self) -> None:
        base = {"project_id": "p", "title": "t"}
        TaskCreateRequest(**base, dependencies=["11111111-2222-3333-4444-555555555555"] * 50, task_type="t" * 64)
        with self.assertRaises(ValidationError):
            TaskCreateRequest(**base, dependencies=["11111111-2222-3333-4444-555555555555"] * 51)
        with self.assertRaises(ValidationError):
            TaskCreateRequest(**base, task_type="t" * 65)
        with self.assertRaises(ValidationError):
            TaskCreateRequest(**base, task_type="")


if __name__ == "__main__":
    unittest.main()
