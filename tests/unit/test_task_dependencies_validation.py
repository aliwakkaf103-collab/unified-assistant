from __future__ import annotations

import sys
import unittest
from pathlib import Path
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("packages/contracts", "packages/domain"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from pydantic import ValidationError  # noqa: E402

from contracts import TaskCreateRequest  # noqa: E402


def _req(deps):
    return TaskCreateRequest(project_id=str(uuid4()), title="t", task_type="research", dependencies=deps)


class TestDependencies(unittest.TestCase):
    def test_duplicates_collapsed_in_order(self):
        a, b = str(uuid4()), str(uuid4())
        self.assertEqual(_req([a, b, a.upper(), b]).dependencies, [a, b])

    def test_non_uuid_rejected(self):
        with self.assertRaises(ValidationError):
            _req(["not-a-uuid"])

    def test_cap(self):
        with self.assertRaises(ValidationError):
            _req([str(uuid4()) for _ in range(51)])
        self.assertEqual(len(_req([str(uuid4()) for _ in range(50)]).dependencies), 50)

    def test_empty_default(self):
        self.assertEqual(_req([]).dependencies, [])


if __name__ == "__main__":
    unittest.main()
