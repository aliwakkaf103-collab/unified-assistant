"""X-Correlation-ID / X-Trace-ID headers must be sanitized like X-Request-ID.

Companion to the X-Request-ID fix: get_current_context (deps.py) trusted the
client-supplied X-Correlation-ID and X-Trace-ID headers verbatim and stored
them on the TenantContext that flows into request-scoped structured logs.
They now pass through the same sanitize_request_id gate, falling back to the
request id / a fresh UUID when the header is missing or unsafe.
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api",):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.envelope import sanitize_request_id  # noqa: E402

DEPS = Path(__file__).resolve().parents[2] / "apps/api/app/deps.py"


class TestCorrTraceSanitize(unittest.TestCase):
    def test_deps_sanitizes_both_headers(self):
        src = DEPS.read_text()
        self.assertIn("sanitize_request_id(x_correlation_id)", src)
        self.assertIn("sanitize_request_id(x_trace_id)", src)

    def test_valid_correlation_style_tokens_pass(self):
        self.assertEqual(sanitize_request_id("corr-01HF9:web+ios"), "corr-01HF9:web+ios")

    def test_unsafe_values_rejected(self):
        self.assertIsNone(sanitize_request_id("bad value"))
        self.assertIsNone(sanitize_request_id("x" * 200))


if __name__ == "__main__":
    unittest.main()
