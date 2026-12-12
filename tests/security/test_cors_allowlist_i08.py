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
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


class TestCors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def _preflight(self, origin, method="POST"):
        return self.client.options(
            "/api/v1/auth/session",
            headers={"Origin": origin, "Access-Control-Request-Method": method, "Access-Control-Request-Headers": "content-type,x-csrf-token"},
        )

    def test_allowed_origin_gets_echo_and_credentials(self):
        from app.config import settings

        origin = settings.cors_origins_list[0]
        r = self._preflight(origin)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get("access-control-allow-origin"), origin)
        self.assertEqual(r.headers.get("access-control-allow-credentials"), "true")

    def test_foreign_origin_gets_no_allow_origin(self):
        for evil in ("https://evil.example", "http://localhost:5173.evil.example", "null"):
            r = self._preflight(evil)
            self.assertNotEqual(r.headers.get("access-control-allow-origin"), evil, evil)
            self.assertNotEqual(r.headers.get("access-control-allow-origin"), "*", evil)

    def test_no_wildcard_origin_with_credentials(self):
        from app.config import settings

        self.assertNotIn("*", settings.cors_origins_list)

    def test_unexpected_method_and_header_not_allowed(self):
        from app.config import settings

        origin = settings.cors_origins_list[0]
        r = self.client.options("/api/v1/auth/session", headers={"Origin": origin, "Access-Control-Request-Method": "TRACE"})
        self.assertEqual(r.status_code, 400)
        r = self.client.options("/api/v1/auth/session", headers={"Origin": origin, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "x-evil-header"})
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
