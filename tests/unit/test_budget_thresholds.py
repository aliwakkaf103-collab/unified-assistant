"""Budget alert thresholds: warn >= critical would mislabel every warning-tier
alert as critical (budget.py checks critical first). The contract now enforces
warn < critical."""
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

from contracts import BudgetUpdateRequest  # noqa: E402


class TestBudgetThresholds(unittest.TestCase):
    def test_warn_must_be_below_critical(self) -> None:
        with self.assertRaises(ValidationError):
            BudgetUpdateRequest(daily_limit_usd=10, monthly_limit_usd=100, warn_threshold_pct=95, critical_threshold_pct=10)
        with self.assertRaises(ValidationError):
            BudgetUpdateRequest(daily_limit_usd=10, monthly_limit_usd=100, warn_threshold_pct=90, critical_threshold_pct=90)

    def test_valid_thresholds_accepted(self) -> None:
        req = BudgetUpdateRequest(daily_limit_usd=10, monthly_limit_usd=100)
        self.assertEqual((req.warn_threshold_pct, req.critical_threshold_pct), (70, 90))
        BudgetUpdateRequest(daily_limit_usd=0.5, monthly_limit_usd=1.5, warn_threshold_pct=50, critical_threshold_pct=99)

    def test_zero_and_negative_limits_rejected(self) -> None:
        for bad in (0, -5):
            with self.assertRaises(ValidationError):
                BudgetUpdateRequest(daily_limit_usd=bad, monthly_limit_usd=100)
            with self.assertRaises(ValidationError):
                BudgetUpdateRequest(daily_limit_usd=10, monthly_limit_usd=bad)


if __name__ == "__main__":
    unittest.main()
