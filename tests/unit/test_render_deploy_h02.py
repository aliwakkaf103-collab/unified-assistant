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
import contextlib  # noqa: E402
import io  # noqa: E402

mod = load_script("render_deploy")


class TestRenderDeploy(unittest.TestCase):
    def test_request_shape(self):
        req = mod.build_request("srv-abc123", "KEY", clear_cache=True)
        self.assertEqual(req.full_url, "https://api.render.com/v1/services/srv-abc123/deploys")
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(req.get_header("Authorization"), "Bearer KEY")
        self.assertIn(b"clear", req.data)

    def test_rejects_bad_service_id(self):
        with self.assertRaises(ValueError):
            mod.build_request("not-a-service", "KEY")

    def test_dry_run_sends_nothing_and_hides_key(self):
        os.environ["RENDER_API_KEY"] = "SUPERSECRETKEY"
        buf = io.StringIO()
        sent = []
        orig = mod.urllib.request.urlopen
        mod.urllib.request.urlopen = lambda *a, **k: sent.append(1)
        try:
            with contextlib.redirect_stdout(buf):
                rc = mod.main(["--service", "srv-abc"])
        finally:
            mod.urllib.request.urlopen = orig
            del os.environ["RENDER_API_KEY"]
        self.assertEqual(rc, 0)
        self.assertEqual(sent, [])
        self.assertNotIn("SUPERSECRETKEY", buf.getvalue())
        self.assertIn("dry run", buf.getvalue())

    def test_missing_key(self):
        os.environ.pop("RENDER_API_KEY", None)
        self.assertEqual(mod.main(["--service", "srv-abc"]), 2)


if __name__ == "__main__":
    unittest.main()
