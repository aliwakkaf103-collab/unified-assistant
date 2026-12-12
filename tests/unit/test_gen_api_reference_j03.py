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

mod = load_script("gen_api_reference")

SPEC = {"paths": {
    "/api/v1/a": {"get": {"tags": ["Health"], "summary": "Live | check"}},
    "/api/v1/b": {"post": {"tags": ["Tasks"], "summary": "Create", "security": [{"BearerAuth": []}]},
                  "delete": {"summary": "Del"}},
}}


class TestGen(unittest.TestCase):
    def test_render_groups_and_auth(self):
        md = mod.render(SPEC)
        self.assertIn("Operations: **3**", md)
        self.assertIn("## Health", md)
        self.assertIn("| GET | `/api/v1/a` | Live / check | no |", md)
        self.assertIn("| POST | `/api/v1/b` | Create | yes |", md)
        self.assertIn("## Other", md)

    def test_empty_spec(self):
        self.assertIn("Operations: **0**", mod.render({}))

    def test_generates_from_live_app(self):
        out = Path(tempfile.mkdtemp()) / "api.md"
        self.assertEqual(mod.main([str(out)]), 0)
        text = out.read_text(encoding="utf-8")
        self.assertIn("/api/v1/livez", text)
        self.assertIn("/api/v1/auth/session", text)
        self.assertGreater(text.count("| GET |") + text.count("| POST |"), 50)


if __name__ == "__main__":
    unittest.main()
