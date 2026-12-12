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

from policies.security_headers import review_headers  # noqa: E402

class TestReviewFunction(unittest.TestCase):
    def test_good_headers(self):
        good = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
                "Strict-Transport-Security": "max-age=31536000; includeSubDomains", "Content-Security-Policy": "default-src 'self'"}
        self.assertEqual(review_headers(good), {"missing": [], "weak": []})

    def test_weak_and_missing(self):
        out = review_headers({"X-Content-Type-Options": "sniff", "Strict-Transport-Security": "max-age=60"})
        self.assertIn("x-content-type-options", out["weak"])
        self.assertIn("strict-transport-security", out["weak"])
        self.assertIn("x-frame-options", out["missing"])

    def test_http_skips_hsts(self):
        self.assertNotIn("strict-transport-security", review_headers({}, is_https=False)["missing"])

    def test_garbage_hsts_value_is_weak_not_crash(self):
        self.assertIn("strict-transport-security", review_headers({"Strict-Transport-Security": "max-age=abc"})["weak"])


class TestApiHeaders(unittest.TestCase):
    """S10: probe test. Same check a live prober runs against the deployed API."""

    PATHS = ["/api/v1/health/live", "/api/v1/does-not-exist", "/api/v1/auth/login"]

    def test_api_sends_all_required_headers(self):
        client = TestClient(app)
        for path in self.PATHS:
            resp = client.get(path)
            self.assertEqual(review_headers(resp.headers, is_https=True), {"missing": [], "weak": []}, path)

    def test_headers_on_error_and_post(self):
        resp = TestClient(app).post("/api/v1/auth/login", json={})
        self.assertEqual(resp.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(resp.headers.get("x-frame-options"), "DENY")

    def test_docs_page_has_no_strict_csp(self):
        resp = TestClient(app).get("/api/v1/docs")
        if resp.status_code == 404:
            self.skipTest("docs are disabled when APP_ENV=production")
        self.assertEqual(resp.headers.get("x-content-type-options"), "nosniff")
        self.assertNotIn("content-security-policy", resp.headers)


if __name__ == "__main__":
    unittest.main()
