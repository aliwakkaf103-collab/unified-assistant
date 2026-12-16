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

mod = load_script("secret_scan")
# Fake credentials are assembled at runtime so this file never contains a real-looking secret.
GH = "gh" + "p_" + "A1b2C3d4E5" * 4
OA = "s" + "k-" + "Z9y8X7w6V5" * 3
GOOGLE = "AI" + "za" + "A" * 35
PEM = "-----BEGIN " + "RSA PRIVATE KEY-----"


class TestScan(unittest.TestCase):
    def test_detects_rules_without_echoing_secret(self):
        for secret, rule in ((GH, "github-token"), (OA, "openai-style-key"), (GOOGLE, "google-api-key"), (PEM, "private-key-block")):
            hits = mod.scan_lines([f"x = '{secret}'"], "f.py")
            self.assertEqual([h[2] for h in hits][:1], [rule], rule)
            self.assertNotIn(secret, repr(hits))

    def test_assigned_secret_and_placeholders(self):
        self.assertTrue(mod.scan_lines(['password = "Tr0ub4dor-and-more-1234"']))
        self.assertFalse(mod.scan_lines(['password = "replace-with-a-real-value-here"']))
        self.assertFalse(mod.scan_lines(['api_key = os.getenv("API_KEY_NAME_HERE")']))
        self.assertFalse(mod.scan_lines(["just normal code"]))

    def test_allow_marker(self):
        self.assertEqual(mod.scan_lines([f"t = '{GH}'  # secret-scan:allow"]), [])

    def test_diff_scans_added_lines_only_with_line_numbers(self):
        diff = "\n".join([
            "diff --git a/app.py b/app.py", "--- a/app.py", "+++ b/app.py", "@@ -1,2 +10,3 @@",
            " context line", f"-old = '{GH}'", "+safe = 1", f"+leak = '{OA}'",
        ])
        hits = mod.scan_diff(diff)
        self.assertEqual(hits, [("app.py", 12, "openai-style-key")])

    def test_hook_file_is_executable_and_calls_scanner(self):
        hook = ROOT_DIR / "scripts" / "githooks" / "pre-push"
        self.assertTrue(os.access(hook, os.X_OK))
        self.assertIn("secret_scan.py", hook.read_text())

    def test_main_stdin_exit_codes(self):
        import io
        import contextlib

        clean = "+++ b/a.py\n@@ -0,0 +1 @@\n+x = 1\n"
        dirty = f"+++ b/a.py\n@@ -0,0 +1 @@\n+k = '{GH}'\n"
        for text, code in ((clean, 0), (dirty, 1)):
            sys.stdin = io.StringIO(text)
            try:
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(mod.main(["--stdin"]), code)
            finally:
                sys.stdin = sys.__stdin__


if __name__ == "__main__":
    unittest.main()
