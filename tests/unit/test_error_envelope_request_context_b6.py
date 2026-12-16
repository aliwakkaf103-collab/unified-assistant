"""Global error envelope and request-context behaviour: unknown route, wrong method, malformed JSON,
validation details, 500 without leaking the exception, X-Request-ID echo, traceparent handling."""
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
from app.observability import extract_trace_id  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402


class TestErrorEnvelope(unittest.TestCase):
    def setUp(self) -> None:
        self.c = TestClient(app, raise_server_exceptions=False)
        auth_rate_limiter.reset()

    def _assert_envelope(self, r, status: int, code: str, *, header: bool = True) -> dict:
        self.assertEqual(r.status_code, status, r.text)
        body = r.json()
        self.assertEqual(body["error"]["code"], code)
        self.assertEqual(set(body), {"error", "meta"})
        self.assertEqual(body["meta"]["schema_version"], "1.0")
        if header:
            self.assertEqual(body["meta"]["request_id"], r.headers["X-Request-ID"])
        self.assertTrue(body["meta"]["request_id"])
        return body

    def test_unknown_route_is_404_envelope(self) -> None:
        self._assert_envelope(self.c.get("/api/v1/definitely-not-a-route"), 404, "NOT_FOUND")

    def test_wrong_method_is_405_envelope(self) -> None:
        self._assert_envelope(self.c.post("/api/v1/health/live"), 405, "METHOD_NOT_ALLOWED")

    def test_malformed_json_body_is_422_validation_without_echoing_input(self) -> None:
        r = self.c.post("/api/v1/auth/session", content='{"email": "a@b.c", "password": ', headers={"Content-Type": "application/json"})
        body = self._assert_envelope(r, 422, "VALIDATION_ERROR")
        self.assertNotIn("a@b.c", r.text)
        self.assertTrue(body["error"]["details"])

    def test_validation_details_only_expose_loc_msg_type(self) -> None:
        r = self.c.post("/api/v1/auth/session", json={"email": "x@example.test", "password": 12345})
        body = self._assert_envelope(r, 422, "VALIDATION_ERROR")
        for d in body["error"]["details"]:
            self.assertEqual(set(d), {"loc", "msg", "type"})
        self.assertNotIn("12345", r.text)
        self.assertNotIn("x@example.test", r.text)

    def test_unhandled_exception_is_generic_500_without_leak(self) -> None:
        with mock.patch.object(system_mod, "lockdown_enabled", side_effect=RuntimeError("db password is hunter2")):
            r = self.c.get("/api/v1/public/status")
        body = self._assert_envelope(r, 500, "INTERNAL_ERROR", header=False)  # the 500 handler sits outside the request-id middleware: body meta carries the id, the header is absent
        self.assertNotIn("hunter2", r.text)
        self.assertEqual(body["error"]["message"], "An unexpected error occurred")

    def test_request_id_is_echoed_or_generated(self) -> None:
        r = self.c.get("/api/v1/health/live", headers={"X-Request-ID": "req-abc-123"})
        self.assertEqual(r.headers["X-Request-ID"], "req-abc-123")
        self.assertEqual(r.json()["meta"]["request_id"], "req-abc-123")
        a = self.c.get("/api/v1/health/live").headers["X-Request-ID"]
        b = self.c.get("/api/v1/health/live").headers["X-Request-ID"]
        self.assertNotEqual(a, b)
        self.assertEqual(len(a), 36)

    def test_trace_id_header_present_and_follows_valid_traceparent(self) -> None:
        tid = "0af7651916cd43dd8448eb211c80319c"
        r = self.c.get("/api/v1/health/live", headers={"traceparent": f"00-{tid}-b7ad6b7169203331-01"})
        self.assertEqual(r.headers["X-Trace-Id"], tid)
        r = self.c.get("/api/v1/health/live", headers={"traceparent": "garbage"})
        self.assertRegex(r.headers["X-Trace-Id"], r"^[0-9a-f]{32}$")

    def test_extract_trace_id_rejects_wrong_shapes(self) -> None:
        for bad in (None, "", "00-short-b7ad6b7169203331-01", "00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331", "a-b"):
            self.assertRegex(extract_trace_id(bad), r"^[0-9a-f]{32}$")
        self.assertEqual(extract_trace_id(" 00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01 "), "0af7651916cd43dd8448eb211c80319c")


if __name__ == "__main__":
    unittest.main()
