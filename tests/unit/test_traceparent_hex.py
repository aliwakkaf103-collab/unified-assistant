"""traceparent trace_id must be validated as 32 lowercase hex before echo.

Found 2026-12-03: extract_trace_id checked only the segment count and the
trace_id length, so a header like
`00-ZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZ-00ff...-01` (32 non-hex chars) was
accepted and echoed verbatim into the X-Trace-Id response header and
trace-scoped log fields. It now requires exactly 32 lowercase hex chars per
the W3C traceparent spec; anything else falls back to a fresh trace id.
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

from app.observability import extract_trace_id  # noqa: E402


class TestTraceparentHex(unittest.TestCase):
    def test_valid_traceparent_accepted(self):
        tid = "0af7651916cd43dd8448eb211c80319c"
        self.assertEqual(extract_trace_id(f"00-{tid}-b7ad6b7169203331-01"), tid)

    def test_non_hex_rejected(self):
        bad = "Z" * 32
        self.assertNotEqual(extract_trace_id(f"00-{bad}-b7ad6b7169203331-01"), bad)

    def test_uppercase_hex_rejected(self):
        up = "0AF7651916CD43DD8448EB211C80319C"
        self.assertNotEqual(extract_trace_id(f"00-{up}-b7ad6b7169203331-01"), up)

    def test_control_chars_rejected(self):
        bad = "0af7651916cd43dd8448eb211c8031\nX"
        self.assertEqual(len(bad), 32)
        self.assertNotEqual(extract_trace_id(f"00-{bad}-b7ad6b7169203331-01"), bad)

    def test_missing_or_malformed_generates(self):
        self.assertEqual(len(extract_trace_id(None)), 32)
        self.assertEqual(len(extract_trace_id("garbage")), 32)
        self.assertEqual(len(extract_trace_id("00-short-00-01")), 32)


if __name__ == "__main__":
    unittest.main()
