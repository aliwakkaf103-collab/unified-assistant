import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


class TestApiHeadersBatch10(unittest.TestCase):
    def test_permissions_policy_on_every_response(self):
        c = TestClient(app, raise_server_exceptions=False)
        for path in ("/api/v1/public/status", "/api/v1/does-not-exist"):
            r = c.get(path)
            self.assertEqual(r.headers.get("permissions-policy"), "camera=(), geolocation=(), microphone=()", path)

    def test_api_answers_are_not_cached(self):
        r = TestClient(app, raise_server_exceptions=False).get("/api/v1/public/status")
        self.assertEqual(r.headers.get("cache-control"), "no-store")


if __name__ == "__main__":
    unittest.main()
