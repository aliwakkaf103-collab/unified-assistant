"""Client-supplied X-Request-ID must be sanitized before echo/logging.

Found 2026-12-03: request_context_middleware (main.py) and get_request_id
(envelope.py) trusted the X-Request-ID header verbatim and echoed it into
the X-Request-ID response header and request-scoped log fields. An
attacker-controlled value with whitespace/control characters (or unbounded
length) could corrupt log lines or smuggle content into response headers.
sanitize_request_id now accepts only a bounded printable token
(<=128 chars of [A-Za-z0-9._:+-]); anything else falls back to a fresh
server-generated UUID.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api",):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.envelope import sanitize_request_id  # noqa: E402


class TestSanitizeRequestId(unittest.TestCase):
    def test_valid_token_passes_through(self):
        self.assertEqual(sanitize_request_id("req-abc_123.456:xy+z"), "req-abc_123.456:xy+z")

    def test_uuid_passes_through(self):
        self.assertEqual(
            sanitize_request_id("7c9e6679-7425-40de-944b-e07fc1f90ae7"),
            "7c9e6679-7425-40de-944b-e07fc1f90ae7",
        )

    def test_whitespace_rejected(self):
        self.assertIsNone(sanitize_request_id("req id with spaces"))
        self.assertIsNone(sanitize_request_id("req\tid"))
        self.assertIsNone(sanitize_request_id("req\nid"))
        self.assertIsNone(sanitize_request_id("req\rid"))

    def test_oversized_rejected(self):
        self.assertIsNone(sanitize_request_id("a" * 129))
        self.assertEqual(sanitize_request_id("a" * 128), "a" * 128)

    def test_empty_and_none_rejected(self):
        self.assertIsNone(sanitize_request_id(""))
        self.assertIsNone(sanitize_request_id(None))

    def test_non_ascii_rejected(self):
        self.assertIsNone(sanitize_request_id("req-ىعربي"))


if __name__ == "__main__":
    unittest.main()
