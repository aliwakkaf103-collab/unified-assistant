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
import subprocess  # noqa: E402

mod = load_script("gen_changelog")


class TestChangelog(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(mod.parse_subject("E02: memory correction"), ("Memory & knowledge", "E02: memory correction"))
        self.assertEqual(mod.parse_subject("H05 - log redaction")[0], "Platform & reliability")
        self.assertEqual(mod.parse_subject("B2 claims lanes"), ("Other", "B2 claims lanes"))
        self.assertEqual(mod.parse_subject("fix typo"), ("Other", "fix typo"))

    def test_render_groups_and_skips_merges(self):
        md = mod.render(["F01: catalog", "E03: export", "E02: correction", "Merge branch x", "random"], "v1")
        self.assertTrue(md.startswith("## v1"))
        self.assertLess(md.index("### Memory & knowledge"), md.index("### Agents & skills"))
        self.assertLess(md.index("E02:"), md.index("E03:"))
        self.assertIn("### Other\n- random", md)
        self.assertNotIn("Merge", md)

    def test_empty(self):
        self.assertIn("_No changes._", mod.render([]))

    def test_against_real_git_history(self):
        with tempfile.TemporaryDirectory() as d:
            env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
            run = lambda *a: subprocess.run(["git", *a], cwd=d, env=env, check=True, capture_output=True)
            run("init", "-q")
            for i, msg in enumerate(["J09: changelog", "G01: refresh job"]):
                Path(d, f"f{i}").write_text("x")
                run("add", "-A")
                run("commit", "-qm", msg)
            cwd = os.getcwd()
            os.chdir(d)
            try:
                subs = mod.git_subjects(None)
                since = mod.git_subjects("HEAD~1")
            finally:
                os.chdir(cwd)
            self.assertEqual(subs, ["G01: refresh job", "J09: changelog"])
            self.assertEqual(since, ["G01: refresh job"])


if __name__ == "__main__":
    unittest.main()
