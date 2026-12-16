"""B7: server-rendered HTML pages must escape every reflected value."""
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
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402

PAYLOAD = '<img src=x onerror=alert(1)><form action="https://evil.example"><input name=p></form>"\'&'


class TestReflectedHtml(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._saved = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        init_db(_DB_URL)

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._saved is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._saved

    def test_integration_callback_escapes_error_param(self):
        r = TestClient(app, raise_server_exceptions=False).get("/api/v1/integrations/google/callback", params={"error": PAYLOAD})
        self.assertEqual(r.status_code, 400)
        self.assertNotIn("<img", r.text)
        self.assertNotIn("<form", r.text)
        self.assertIn("&lt;img", r.text)

    def test_integration_callback_escapes_state_and_code_paths(self):
        client = TestClient(app, raise_server_exceptions=False)
        for params in ({"code": PAYLOAD, "state": PAYLOAD}, {"code": "x"}, {"state": PAYLOAD}):
            r = client.get("/api/v1/integrations/google/callback", params=params)
            self.assertNotIn("<img", r.text)
            self.assertNotIn("<form", r.text)

    def test_html_pages_always_carry_a_locked_down_csp(self):
        r = TestClient(app, raise_server_exceptions=False).get("/api/v1/integrations/google/callback", params={"error": "x"})
        self.assertIn("text/html", r.headers["content-type"])
        self.assertIn("default-src 'none'", r.headers["content-security-policy"])
        self.assertIn("frame-ancestors 'none'", r.headers["content-security-policy"])


if __name__ == "__main__":
    unittest.main()
