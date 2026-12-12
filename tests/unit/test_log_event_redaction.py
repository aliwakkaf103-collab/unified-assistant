"""log_event redacts secret-shaped fields before writing log lines.

log_redaction.redact_fields existed but was never wired into the logging
path (its own module docstring flagged this as the follow-up), so any
log_event call that accidentally received a token, password or bearer
string would write it to logs in clear. log_event now redacts every field
on the way out. Fake secrets are assembled at runtime.
"""
from __future__ import annotations

import json
import logging
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.observability import log_event  # noqa: E402

GH = "gh" + "p_" + "A1b2C3d4E5" * 4


class TestLogEventRedaction(unittest.TestCase):
    def _capture(self, **fields) -> dict:
        import io

        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        target = logging.getLogger("a30")
        target.addHandler(handler)
        try:
            log_event("test.event", **fields)
        finally:
            target.removeHandler(handler)
        line = stream.getvalue().strip().splitlines()[-1]
        return json.loads(line)

    def test_sensitive_key_redacted(self):
        rec = self._capture(user="ali", api_key=GH)
        self.assertEqual(rec["user"], "ali")
        self.assertNotIn(GH, json.dumps(rec))

    def test_secret_in_string_value_redacted(self):
        rec = self._capture(detail=f"token {GH} seen")
        self.assertNotIn(GH, rec["detail"])

    def test_nested_secret_redacted(self):
        rec = self._capture(ctx={"authorization": "Bearer " + GH, "ok": 1})
        self.assertNotIn(GH, json.dumps(rec))
        self.assertEqual(rec["ctx"]["ok"], 1)

    def test_none_fields_dropped_and_plain_values_kept(self):
        rec = self._capture(tenant="t1", missing=None, count=3)
        self.assertNotIn("missing", rec)
        self.assertEqual(rec["count"], 3)
        self.assertEqual(rec["event"], "test.event")


if __name__ == "__main__":
    unittest.main()
