from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)
import importlib.util  # noqa: E402


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT_DIR / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

mod = load_script("error_budget_report")


def _recs(ok, bad):
    return [{"ok": True, "latency_ms": 100 + i} for i in range(ok)] + [{"ok": False} for _ in range(bad)]


class TestBudget(unittest.TestCase):
    def test_ok(self):
        r = mod.report(_recs(399, 1), 99.0)
        self.assertEqual(r["verdict"], "ok")
        self.assertEqual(r["failed"], 1)
        self.assertEqual(r["allowed_failures"], 4.0)

    def test_exhausted(self):
        self.assertEqual(mod.report(_recs(90, 10), 99.0)["verdict"], "budget-exhausted")

    def test_no_data_and_bad_lines(self):
        self.assertEqual(mod.report([])["verdict"], "no-data")
        recs = mod.parse_lines(["", "not json", '{"ok": true, "latency_ms": 5}', '{"x": 1}', "[1]"])
        self.assertEqual(len(recs), 1)

    def test_perfect_slo_100(self):
        self.assertEqual(mod.report(_recs(10, 0), 100.0)["budget_burn"], 0.0)
        self.assertIsNone(mod.report(_recs(10, 1), 100.0)["budget_burn"])


if __name__ == "__main__":
    unittest.main()
