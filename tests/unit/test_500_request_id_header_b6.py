"""Unhandled 500s must carry the X-Request-ID response header (the 500 handler runs outside the
request-id middleware), matching meta.request_id and echoing a client-supplied id."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi.testclient import TestClient  # noqa: E402
import app.main as main_mod  # noqa: E402
import app.system_api as system_mod  # noqa: E402
from app.main import app  # noqa: E402


class TestFiveHundredRequestId(unittest.TestCase):
    def test_500_has_request_id_header_matching_body(self) -> None:
        c = TestClient(app, raise_server_exceptions=False)
        with mock.patch.object(system_mod, "lockdown_enabled", side_effect=RuntimeError("boom")):
            r = c.get("/api/v1/public/status")
            self.assertEqual(r.status_code, 500)
            self.assertEqual(r.headers["X-Request-ID"], r.json()["meta"]["request_id"])
            r2 = c.get("/api/v1/public/status", headers={"X-Request-ID": "trace-me-1"})
        self.assertEqual(r2.headers["X-Request-ID"], "trace-me-1")
        self.assertEqual(r2.json()["meta"]["request_id"], "trace-me-1")
        self.assertNotIn("boom", r2.text)


if __name__ == "__main__":
    unittest.main()
