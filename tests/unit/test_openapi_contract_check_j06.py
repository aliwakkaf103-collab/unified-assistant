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

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"
os.environ["A30_LOCKDOWN"] = "false"

from app.db import get_connection, init_db  # noqa: E402
from app.helpers import utc_now  # noqa: E402
import importlib.util  # noqa: E402


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT_DIR / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

mod = load_script("openapi_contract_check")

# FINDING (J06): at the time of writing, openapi.yaml lacks one operation the live app serves
# (conversation delete). Recorded here so the gap is explicit; when openapi.yaml is regenerated,
# set this to an empty list and the test keeps guarding the contract.
KNOWN_MISSING_FROM_FILE: list = []


class TestCompare(unittest.TestCase):
    def test_compare_logic(self):
        live = {"paths": {"/a": {"get": {"summary": "s", "tags": ["t"]}, "post": {}}, "/b": {"get": {"summary": "s", "tags": ["t"]}}}}
        filed = {"paths": {"/a": {"get": {}}, "/c": {"get": {}}}}
        out = mod.compare(live, filed)
        self.assertEqual(out["missing_from_file"], [("/a", "POST"), ("/b", "GET")])
        self.assertEqual(out["only_in_file"], [("/c", "GET")])
        self.assertEqual(out["no_summary_or_tag"], ["POST /a"])

    def test_identical_is_clean(self):
        spec = {"paths": {"/a": {"get": {"summary": "s", "tags": ["t"]}}}}
        self.assertEqual(mod.compare(spec, spec), {"missing_from_file": [], "only_in_file": [], "no_summary_or_tag": []})


class TestRealContract(unittest.TestCase):
    def test_real_app_vs_openapi_yaml(self):
        out = mod.compare(mod.load_live(), mod.load_file())
        self.assertEqual(out["missing_from_file"], KNOWN_MISSING_FROM_FILE)
        self.assertEqual(out["only_in_file"], [])
        self.assertEqual(out["no_summary_or_tag"], [])


if __name__ == "__main__":
    unittest.main()
