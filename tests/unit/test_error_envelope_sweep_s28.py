"""S28: every error path returns the standard envelope (error.code/message/details + meta.request_id/schema_version)."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[2]
for p in [ROOT_DIR / "apps" / "api", ROOT_DIR / "packages" / "domain", ROOT_DIR / "packages" / "contracts",
          ROOT_DIR / "packages" / "policies", ROOT_DIR / "packages" / "providers", ROOT_DIR / "apps" / "worker"]:
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


class TestErrorEnvelopeSweepS28(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["DATABASE_URL"] = f"sqlite:///{Path(self.tmp.name) / 's28.db'}"
        os.environ["APP_ENV"] = "development"
        os.environ["APP_SECRET_KEY"] = "test-s28-secret-key-at-least-32-chars-long"
        from app.db import init_db
        from app.main import app
        init_db()
        self.client = TestClient(app, raise_server_exceptions=False)

    def tearDown(self) -> None:
        from app.main import app

        # Probe routes must not leak into other tests (the openapi contract test walks every route).
        app.router.routes[:] = [r for r in app.router.routes if "_s28_probe" not in getattr(r, "path", "")]
        app.openapi_schema = None
        self.tmp.cleanup()

    def _assert_envelope(self, r, status, code=None):
        self.assertEqual(r.status_code, status)
        body = r.json()
        if code:
            self.assertEqual(body["error"]["code"], code)
        self.assertEqual(set(body["error"]), {"code", "message", "details"})
        self.assertLessEqual(set(body["meta"]), {"request_id", "schema_version"})
        text = r.text
        for needle in ("Traceback", "File \"", ".py", "SELECT ", "INSERT INTO", "psycopg", "sqlite3", "Error:", "Exception"):
            self.assertNotIn(needle, text, needle)
        self.assertTrue(body["meta"]["request_id"])
        self.assertTrue(body["meta"].get("schema_version"))

    def test_404_and_405(self):
        self._assert_envelope(self.client.get("/api/v1/does-not-exist"), 404, "NOT_FOUND")
        self._assert_envelope(self.client.post("/api/v1/livez"), 405, "METHOD_NOT_ALLOWED")

    def test_401_unauthenticated(self):
        r = self.client.get("/api/v1/tasks")
        self.assertIn(r.status_code, (401, 403))
        self.assertIn("error", r.json())

    def test_413_envelope_has_schema_version(self):
        r = self.client.post("/api/v1/auth/session", content=b"x" * (1024 * 1024 + 1),
                             headers={"content-type": "application/json"})
        self._assert_envelope(r, 413, "REQUEST_TOO_LARGE")

    def test_bad_json_body(self):
        r = self.client.post("/api/v1/auth/session", content=b"{not json", headers={"content-type": "application/json"})
        self._assert_envelope(r, 422)

    def test_bad_uuid_path(self):
        r = self.client.get("/api/v1/conversations/not-a-uuid/messages")
        self.assertIn(r.status_code, (401, 403, 404, 422))
        self._assert_envelope(r, r.status_code)

    def test_simulated_db_error_is_generic_500(self):
        from app.main import app

        @app.get("/api/v1/_s28_probe_db", include_in_schema=False)
        def _boom():
            raise RuntimeError('psycopg.errors.UndefinedTable: relation "x" does not exist: SELECT * FROM x at /srv/app/db.py line 9')

        r = self.client.get("/api/v1/_s28_probe_db")
        self._assert_envelope(r, 500, "INTERNAL_ERROR")

    def test_leaky_http_exception_detail_is_scrubbed(self):
        from fastapi import HTTPException

        from app.main import app

        @app.get("/api/v1/_s28_probe_http", include_in_schema=False)
        def _leak():
            raise HTTPException(status_code=400, detail="KeyError: 'x' in /srv/app/main.py")

        r = self.client.get("/api/v1/_s28_probe_http")
        self._assert_envelope(r, 400, "BAD_REQUEST")

    def test_scrubber_unit(self):
        from app.envelope import scrub_error_text

        self.assertEqual(scrub_error_text("Invalid email address"), "Invalid email address")
        self.assertNotEqual(scrub_error_text("Traceback (most recent call last):"), "Traceback (most recent call last):")
        self.assertEqual(scrub_error_text({"a": ["ValueError: boom", "ok"]}), {"a": ["[redacted]", "ok"]})

    def test_422_validation(self):
        r = self.client.post("/api/v1/auth/session", json={})
        self._assert_envelope(r, 422, "VALIDATION_ERROR")


if __name__ == "__main__":
    unittest.main()
