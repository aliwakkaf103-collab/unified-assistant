"""B7: log redaction covers connection strings, secret-named key/values, extra key shapes and nested containers."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.log_redaction import redact_fields, redact_text  # noqa: E402

LEAKS = {
    "postgresql://u:pw123secret@host:5432/db": "pw123secret",
    "redis://:pw123secret@host:6379": "pw123secret",
    "token: abcdef123456": "abcdef123456",
    "refresh_token=abcdefghijk": "abcdefghijk",
    "Set-Cookie: ai_access_token=cookievalue99": "cookievalue99",
    "client_secret=zzzsecretvalue": "zzzsecretvalue",
    "GOCSPX-abcdefghijklmnopqrstuvwx": "GOCSPX-abcdefghijklmnopqrstuvwx",
    "gsk_abcdefghijklmnopqrstuvwxyz": "gsk_abcdefghijklmnopqrstuvwxyz",
    "re_abcdefghijklmnopqrstuvwxyz123456": "re_abcdefghijklmnopqrstuvwxyz123456",
}


class TestLogRedactionB7(unittest.TestCase):
    def test_secret_shapes_are_removed(self):
        for text, secret in LEAKS.items():
            self.assertNotIn(secret, redact_text(f"failed: {text} (retrying)"), text)

    def test_host_and_plain_text_survive(self):
        out = redact_text("could not connect to postgresql://u:pw@db.internal:5432/app")
        self.assertIn("db.internal:5432/app", out)
        self.assertEqual(redact_text("conversation created in 12 ms"), "conversation created in 12 ms")
        self.assertEqual(redact_text("task-queue-name-with-dashes ok"), "task-queue-name-with-dashes ok")

    def test_nested_dicts_inside_lists_are_redacted(self):
        out = redact_fields({"items": [{"note": "sk-abcdefghijklmnopqrstuvwxyz", "password": "x"}], "d": {"x": [("api_key=abc12345",)]}})
        flat = repr(out)
        self.assertNotIn("sk-abcdefghijklmnopqrstuvwxyz", flat)
        self.assertNotIn("abc12345", flat)
        self.assertEqual(out["items"][0]["password"], "[REDACTED]")

    def test_non_string_values_pass_through(self):
        self.assertEqual(redact_fields({"n": 3, "ok": True, "none_like": 0.5}), {"n": 3, "ok": True, "none_like": 0.5})


if __name__ == "__main__":
    unittest.main()


class TestAccessLogQueryRedaction(unittest.TestCase):
    def test_oauth_code_and_state_are_blanked_in_access_log_lines(self):
        import io
        import logging

        import app.main  # noqa: F401  (installs the filter)

        buf = io.StringIO()
        handler = logging.StreamHandler(buf)
        handler.setFormatter(logging.Formatter("%(message)s"))
        lg = logging.getLogger("uvicorn.access")
        lg.addHandler(handler)
        old_level = lg.level
        lg.setLevel(logging.INFO)
        try:
            lg.info('%s - "%s %s HTTP/%s" %d', "1.2.3.4:5", "GET", "/api/v1/auth/google/callback?code=4/0AXsecretcode&state=abc123&lang=ar", "1.1", 302)
        finally:
            lg.removeHandler(handler)
            lg.setLevel(old_level)
        line = buf.getvalue()
        self.assertNotIn("secretcode", line)
        self.assertNotIn("abc123", line)
        self.assertIn("lang=ar", line)
        self.assertIn("/api/v1/auth/google/callback", line)
