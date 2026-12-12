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
import ast  # noqa: E402
from app.log_redaction import REDACTED, SENSITIVE_KEY_RE, redact_fields, redact_text  # noqa: E402


class TestRedactionHelper(unittest.TestCase):
    def test_text_patterns(self):
        self.assertNotIn("sk-" + "a" * 24, redact_text("key sk-" + "a" * 24 + " end"))
        self.assertNotIn("hunter2", redact_text("password=hunter2"))
        self.assertEqual(redact_text("nothing secret"), "nothing secret")

    def test_fields(self):
        out = redact_fields({"user": "ali", "api_key": "x", "nested": {"token": "t", "ok": 1}, "msg": "bearer: abc123", "items": ["ghp_" + "b" * 25]})
        self.assertEqual(out["user"], "ali")
        self.assertEqual(out["api_key"], REDACTED)
        self.assertEqual(out["nested"], {"token": REDACTED, "ok": 1})
        self.assertNotIn("abc123", out["msg"])
        self.assertNotIn("ghp_", out["items"][0])

    def test_pii_keys_redact(self):
        # Retro finding 1: email addresses are PII and must never reach logs raw.
        out = redact_fields({"email": "a@b.com", "recipient_email": "c@d.com", "user_email": "e@f.com", "ok": 1})
        self.assertEqual(out["email"], REDACTED)
        self.assertEqual(out["recipient_email"], REDACTED)
        self.assertEqual(out["user_email"], REDACTED)
        self.assertEqual(out["ok"], 1)


class TestNoSensitiveKeywordsInLogCalls(unittest.TestCase):
    """Audit: no log_event(...) call in app/worker code passes a keyword whose name looks secret."""

    def test_scan(self):
        offenders = []
        for sub in ("apps/api", "apps/worker", "packages"):
            for path in (ROOT_DIR / sub).rglob("*.py"):
                tree = ast.parse(path.read_text(encoding="utf-8"))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) == "log_event":
                        for kw in node.keywords:
                            if kw.arg and SENSITIVE_KEY_RE.search(kw.arg):
                                offenders.append(f"{path.relative_to(ROOT_DIR)}:{node.lineno} {kw.arg}")
        self.assertEqual(offenders, [], "log_event passes sensitive-looking fields")


if __name__ == "__main__":
    unittest.main()
