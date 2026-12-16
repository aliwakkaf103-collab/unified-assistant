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
import json  # noqa: E402

mod = load_script("dependency_audit")


class TestAudit(unittest.TestCase):
    def test_parse_requirements(self):
        deps = mod.parse_requirements("# c\nfastapi>=0.115.0\nuvicorn[standard]>=0.30.0\nposthog~=8.0\nfoo==1.2.3\nbare\n-r other.txt\n")
        by = {d["name"]: d for d in deps}
        self.assertEqual(by["fastapi"]["spec"], ">=0.115.0")
        self.assertEqual(by["uvicorn"]["extras"], "standard")
        self.assertTrue(by["foo"]["pinned"])
        self.assertFalse(by["bare"]["pinned"])
        self.assertEqual(len(deps), 5)

    def test_parse_package_json(self):
        deps = mod.parse_package_json(json.dumps({"dependencies": {"react": "^18.2.0", "x": "1.0.0"}, "devDependencies": {"vite": "~5.0.0"}}))
        self.assertEqual({d["name"]: d["pinned"] for d in deps}, {"react": False, "x": True, "vite": False})

    def test_report_on_real_repo_with_fake_lookup(self):
        rep = mod.build_report(version_lookup=lambda n: "9.9" if n == "fastapi" else None)
        self.assertGreater(rep["summary"]["python_total"], 5)
        self.assertEqual(rep["python"][0]["name"], "fastapi")
        self.assertEqual(rep["python"][0]["installed"], "9.9")

    def test_installed_version_missing(self):
        self.assertIsNone(mod.installed_version("definitely-not-installed-pkg-xyz"))


if __name__ == "__main__":
    unittest.main()
