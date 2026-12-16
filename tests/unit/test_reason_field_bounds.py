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

from contracts import AgentDefinitionApproveRequest, ApprovalDecisionRequest, TaskCancelRequest  # noqa: E402


class TestReasonFieldBounds(unittest.TestCase):
    def test_bounds(self) -> None:
        TaskCancelRequest(reason="r" * 500)
        ApprovalDecisionRequest(decision="approved", reason="r" * 2000)
        AgentDefinitionApproveRequest(version=1, review_note="n" * 2000)
        with self.assertRaises(ValidationError):
            TaskCancelRequest(reason="r" * 501)
        with self.assertRaises(ValidationError):
            ApprovalDecisionRequest(decision="approved", reason="r" * 2001)
        with self.assertRaises(ValidationError):
            AgentDefinitionApproveRequest(version=1, review_note="n" * 2001)


if __name__ == "__main__":
    unittest.main()
