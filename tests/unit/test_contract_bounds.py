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

from contracts import ApprovalDecisionRequest, PlanExecuteRequest  # noqa: E402


class TestContractBounds(unittest.TestCase):
    def test_approval_reason_is_bounded(self):
        ApprovalDecisionRequest(decision="approved", reason="x" * 2000)
        with self.assertRaises(ValidationError):
            ApprovalDecisionRequest(decision="approved", reason="x" * 2001)

    def test_plan_budget_has_upper_bound(self):
        PlanExecuteRequest(project_id="p", prompt="hi", budget_max_usd=10_000)
        for bad in (10_001, 1e12, 0, -1):
            with self.assertRaises(ValidationError):
                PlanExecuteRequest(project_id="p", prompt="hi", budget_max_usd=bad)

    def test_cancel_reason_is_bounded(self):

        from contracts import TaskCancelRequest as cls
        cls(reason="x" * 500)
        with self.assertRaises(ValidationError):
            cls(reason="x" * 501)


if __name__ == "__main__":
    unittest.main()
