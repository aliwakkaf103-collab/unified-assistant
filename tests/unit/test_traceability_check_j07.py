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

mod = load_script("traceability_check")
TABLE = """| # | x | y | z | w |
|---|---|---|---|---|
| 01 | Core | P2 | missing | `apps/api/app/main.py` |
| 02 | Ghost | P2 | missing | `apps/nowhere/ghost.py`, `memory_items` |
| 03 | Routes | P1 | partial | `GET /health/live` |
"""


class TestTrace(unittest.TestCase):
    def test_parse(self):
        rows = mod.parse_matrix(TABLE)
        self.assertEqual([r["no"] for r in rows], [1, 2, 3])
        self.assertEqual(rows[0]["domain"], "Core")

    def test_judge(self):
        j = mod.judge_targets("`apps/api/app/main.py`")
        self.assertEqual(j["found"], ["apps/api/app/main.py"])
        j = mod.judge_targets("`apps/nowhere/ghost.py`, `memory_items`")
        self.assertEqual((j["missing"], j["not_path"]), (["apps/nowhere/ghost.py"], ["memory_items"]))
        self.assertEqual(mod.judge_targets("`GET /health/live`")["not_path"], ["GET /health/live"])

    def test_real_matrix_has_50_domains(self):
        rows = mod.parse_matrix((ROOT_DIR / "docs" / "TRACEABILITY_MATRIX.md").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 50)

    def test_report_totals(self):
        text = mod.report(mod.parse_matrix(TABLE))
        self.assertIn("Totals: 1 named paths present, 1 missing, across 3 domains.", text)


if __name__ == "__main__":
    unittest.main()
