from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from worker.queue import compute_backoff_seconds  # noqa: E402


class TestBackoffOverflow(unittest.TestCase):
    def test_huge_attempt_hits_cap_instead_of_overflowing(self):
        for attempt in (50, 1100, 10**6):
            v = compute_backoff_seconds(attempt, cap=120.0)
            self.assertGreaterEqual(v, 120.0)
            self.assertLessEqual(v, 121.0)

    def test_normal_growth_unchanged(self):
        self.assertTrue(2.0 <= compute_backoff_seconds(1) <= 3.0)
        self.assertTrue(4.0 <= compute_backoff_seconds(2) <= 5.0)
        self.assertTrue(compute_backoff_seconds(0) >= 2.0)


if __name__ == "__main__":
    unittest.main()
