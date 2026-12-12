"""S20: oversized request bodies get 413 (envelope + security headers); normal and upload-sized bodies still work."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi.testclient import TestClient  # noqa: E402
from app.body_size_mw import DEFAULT_MAX_BODY_BYTES, MIB, max_body_for  # noqa: E402
from app.main import app  # noqa: E402


class TestBodySizeCap(unittest.TestCase):
    def setUp(self):
        self.c = TestClient(app, raise_server_exceptions=False)

    def test_caps_per_route_class(self):
        self.assertEqual(max_body_for("/api/v1/auth/session"), DEFAULT_MAX_BODY_BYTES)
        self.assertGreater(max_body_for("/api/v1/documents/upload"), 26 * MIB)
        self.assertGreater(max_body_for("/api/v1/chat/transcribe"), 32_000_000)
        self.assertGreater(max_body_for("/api/v1/chat/attachments"), 5 * MIB)

    def test_oversized_json_gets_413_envelope(self):
        big = b'{"email":"a@b.co","password":"' + b"x" * (DEFAULT_MAX_BODY_BYTES + 10) + b'"}'
        r = self.c.post("/api/v1/auth/session", content=big, headers={"Content-Type": "application/json"})
        self.assertEqual(r.status_code, 413)
        self.assertEqual(r.json()["error"]["code"], "REQUEST_TOO_LARGE")
        self.assertIn("request_id", r.json()["meta"])
        self.assertEqual(r.headers.get("x-content-type-options"), "nosniff")

    def test_oversized_chunked_body_without_content_length_gets_413(self):
        def gen():
            for _ in range(DEFAULT_MAX_BODY_BYTES // 65536 + 2):
                yield b"x" * 65536

        r = self.c.post("/api/v1/auth/session", content=gen(), headers={"Content-Type": "application/json"})
        self.assertEqual(r.status_code, 413)

    def test_small_body_not_blocked(self):
        r = self.c.post("/api/v1/auth/session", json={})
        self.assertNotEqual(r.status_code, 413)

    def test_upload_route_accepts_body_above_default_cap(self):
        body = b'{"filename":"a.txt","mime_type":"text/plain","content_base64":"' + b"A" * (2 * MIB) + b'"}'
        r = self.c.post("/api/v1/documents/upload", content=body, headers={"Content-Type": "application/json"})
        self.assertNotEqual(r.status_code, 413)  # reaches auth/validation instead

    def test_upload_route_over_its_cap_gets_413(self):
        body = b"x" * (max_body_for("/api/v1/chat/attachments") + 1)
        r = self.c.post("/api/v1/chat/attachments", content=body, headers={"Content-Type": "application/json"})
        self.assertEqual(r.status_code, 413)

    def test_get_unaffected(self):
        self.assertEqual(self.c.get("/api/v1/health/live").status_code, 200)


if __name__ == "__main__":
    unittest.main()
