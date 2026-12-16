"""TaskCreateRequest.input was an unbounded dict stored verbatim as JSON on the
task row. Now rejected (422) past 64 KB serialized."""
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


class TestTaskInputCap(unittest.TestCase):
    def test_huge_input_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            TaskCreateRequest(project_id="p", title="t", input={"blob": "x" * 70000})

    def test_normal_input_accepted(self) -> None:
        req = TaskCreateRequest(project_id="p", title="t", input={"prompt": "summarize", "files": ["a.txt"]})
        self.assertEqual(req.input["prompt"], "summarize")
        TaskCreateRequest(project_id="p", title="t", input={"blob": "x" * 60000})


if __name__ == "__main__":
    unittest.main()
