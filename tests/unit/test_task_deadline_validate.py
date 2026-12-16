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


class TestTaskDeadlineValidate(unittest.TestCase):
    def test_deadline(self) -> None:
        base = {"project_id": "p", "title": "t"}
        TaskCreateRequest(**base)
        TaskCreateRequest(**base, deadline_at="2030-01-01T00:00:00Z")
        TaskCreateRequest(**base, deadline_at="2030-01-01T10:00:00+03:00")
        for bad in ("tomorrow", "2030-13-45", "x" * 100):
            with self.assertRaises(ValidationError):
                TaskCreateRequest(**base, deadline_at=bad)


if __name__ == "__main__":
    unittest.main()
