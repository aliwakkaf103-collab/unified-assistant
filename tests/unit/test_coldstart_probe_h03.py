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

mod = load_script("coldstart_probe")


class _R:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n):
        return b"ok"


class TestProbe(unittest.TestCase):
    def test_classify(self):
        self.assertTrue(mod.classify(35.0, 0.4)["was_cold"])
        self.assertEqual(mod.classify(35.0, 0.4)["cold_start_penalty_seconds"], 34.6)
        self.assertFalse(mod.classify(0.5, 0.4)["was_cold"])
        self.assertFalse(mod.classify(9.0, 8.0)["was_cold"])  # slow but not cold

    def test_timed_get_uses_clock(self):
        ticks = iter([10.0, 12.5])
        status, secs = mod.timed_get("http://x", opener=lambda u, timeout: _R(), clock=lambda: next(ticks))
        self.assertEqual((status, secs), (200, 2.5))

    def test_probe_two_requests(self):
        calls = []
        orig = mod.timed_get
        mod.timed_get = lambda url, **kw: (calls.append(url) or (200, 30.0 if len(calls) == 1 else 0.3))
        try:
            out = mod.probe("http://x")
        finally:
            mod.timed_get = orig
        self.assertEqual(len(calls), 2)
        self.assertTrue(out["was_cold"])


if __name__ == "__main__":
    unittest.main()
