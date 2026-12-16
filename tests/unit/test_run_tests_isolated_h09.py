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

mod = load_script("run_tests_isolated")


class TestRunner(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(mod.classify(0, "1 passed"), "pass")
        self.assertEqual(mod.classify(1, "1 failed"), "fail")
        self.assertEqual(mod.classify(5, "no tests"), "empty")
        self.assertEqual(mod.classify(1, "No module named pytest"), "error")
        self.assertEqual(mod.classify(0, "No module named pytest"), "error")

    def test_env_sets_paths(self):
        env = mod.build_env()
        self.assertIn("apps/api", env["PYTHONPATH"])
        self.assertEqual(env["A30_LOCKDOWN"], "false")

    def test_end_to_end_on_temp_tree(self):
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "tests").mkdir()
            (root / "tests" / "test_good.py").write_text("def test_ok():\n    assert True\n")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(mod.main(["--root", d]), 0)
            self.assertIn('"passed": 1', buf.getvalue())
            (root / "tests" / "test_bad.py").write_text("def test_no():\n    assert False\n")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(mod.main(["--root", d, "-j", "2"]), 1)

    def test_no_tests_is_failure(self):
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "tests").mkdir()
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(mod.main(["--root", d]), 1)

    def test_only_filter(self):
        files = mod.discover(ROOT_DIR / "tests", only="test_run_tests_isolated_h09")
        self.assertEqual(len(files), 1)


if __name__ == "__main__":
    unittest.main()
