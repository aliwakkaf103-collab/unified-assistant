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

mod = load_script("pinning_review")


class TestPinning(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(mod.classify(""), "unconstrained")
        self.assertEqual(mod.classify("==1.0"), "exact")
        self.assertEqual(mod.classify("~=8.0"), "compatible")
        self.assertEqual(mod.classify(">=1.0"), "open-lower-bound")
        self.assertEqual(mod.classify(">=1.0,<2"), "bounded")

    def test_review_and_constraints(self):
        res = mod.review("a>=1\nb==2\nc\n", version_lookup=lambda n: {"a": "1.5", "b": "2"}.get(n))
        self.assertEqual(res["needs_review"], 2)
        self.assertEqual(mod.constraints_text(res), "a==1.5\nb==2\n")
        self.assertIsNone(res["items"][2]["suggest"])

    def test_real_requirements_parse(self):
        res = mod.review((mod.ROOT / "requirements.txt").read_text(encoding="utf-8"), version_lookup=lambda n: "1.0")
        self.assertGreater(len(res["items"]), 5)


if __name__ == "__main__":
    unittest.main()
