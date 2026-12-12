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

mod = load_script("migration_dryrun_check")


def _m(file, rev, down, funcs=("upgrade", "downgrade")):
    return {"file": file, "revision": rev, "down": down, "funcs": set(funcs)}


class TestMigrationCheck(unittest.TestCase):
    def test_real_chain_is_clean(self):
        self.assertEqual(mod.check(mod.load(mod.DEFAULT_DIR)), [])

    def test_good_synthetic(self):
        self.assertEqual(mod.check([_m("0001_a.py", "a", None), _m("0002_b.py", "b", "a")]), [])

    def test_detects_problems(self):
        bad = [_m("0001_a.py", "a", None), _m("0003_b.py", "b", "ghost", funcs=("upgrade",)), _m("0004_c.py", "a", None)]
        out = "\n".join(mod.check(bad))
        for needle in ("duplicate", "ghost", "downgrade", "consecutive", "1 root"):
            self.assertIn(needle, out)

    def test_two_heads(self):
        out = mod.check([_m("0001_a.py", "a", None), _m("0002_b.py", "b", "a"), _m("0003_c.py", "c", "a")])
        self.assertTrue(any("1 head" in p for p in out))

    def test_docstring_revision_mismatch_detected(self):
        bad = [_m("0001_a.py", "a", None), {**_m("0002_b.py", "b", "a"), "doc_rev": "0009_wrong", "doc_down": "a"}]
        out = "\n".join(mod.check(bad))
        self.assertIn("docstring Revision ID", out)

    def test_docstring_revises_mismatch_detected(self):
        bad = [_m("0001_a.py", "a", None), {**_m("0002_b.py", "b", "a"), "doc_rev": "b", "doc_down": "0001_other"}]
        out = "\n".join(mod.check(bad))
        self.assertIn("docstring Revises", out)

    def test_docstring_match_is_clean(self):
        good = [{**_m("0001_a.py", "a", None), "doc_rev": "a"}, {**_m("0002_b.py", "b", "a"), "doc_rev": "b", "doc_down": "a"}]
        self.assertEqual(mod.check(good), [])


if __name__ == "__main__":
    unittest.main()
