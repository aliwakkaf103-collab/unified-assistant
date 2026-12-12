"""G10: inbound-safe mail summary - metadata only, read-only, fail-empty."""
from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/contracts"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

os.environ.setdefault("APP_ENV", "development")

from app.services import mail_inbound_summary as ms  # noqa: E402


class _FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._body = json.dumps(payload).encode()

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args) -> None:
        return None


class TestInboundMailSummary(unittest.TestCase):
    def test_no_connection_returns_empty(self) -> None:
        with patch.object(ms, "_inbound_connection_token", return_value=None):
            self.assertEqual(ms.list_recent_subjects(object()), [])

    def test_summaries_are_metadata_only(self) -> None:
        calls = []

        def fake_urlopen(req, timeout=0):
            calls.append(req.full_url)
            if "messages/" in req.full_url.split("gmail/v1/users/me/")[-1]:
                return _FakeResponse(
                    {
                        "payload": {
                            "headers": [
                                {"name": "From", "value": "sam@example.com"},
                                {"name": "Subject", "value": "Quarterly plan"},
                                {"name": "Date", "value": "Wed, 2 Dec 2026 10:00:00 +0300"},
                            ],
                            # body present upstream but never read by us
                            "body": {"data": "c2VjcmV0"},
                        }
                    }
                )
            return _FakeResponse({"messages": [{"id": "m1"}]})

        with patch.object(ms, "_inbound_connection_token", return_value="tok"), \
             patch("urllib.request.urlopen", side_effect=fake_urlopen):
            items = ms.list_recent_subjects(object())
        self.assertEqual(items, [{"id": "m1", "from": "sam@example.com", "subject": "Quarterly plan", "date": "Wed, 2 Dec 2026 10:00:00 +0300"}])
        # metadata format requested, body never fetched
        self.assertTrue(any("format=metadata" in c for c in calls))
        self.assertFalse(any("format=full" in c or "format=raw" in c for c in calls))

    def test_api_failure_returns_empty(self) -> None:
        with patch.object(ms, "_inbound_connection_token", return_value="tok"), \
             patch("urllib.request.urlopen", side_effect=OSError("down")):
            self.assertEqual(ms.list_recent_subjects(object()), [])

    def test_listing_is_inbox_only_get(self) -> None:
        calls = []
        with patch.object(ms, "_inbound_connection_token", return_value="tok"), \
             patch("urllib.request.urlopen", side_effect=lambda req, timeout=0: calls.append(req) or _FakeResponse({"messages": []})):
            ms.list_recent_subjects(object(), max_results=5)
        self.assertEqual(calls[0].get_method(), "GET")
        self.assertIn("labelIds=INBOX", calls[0].full_url)
        self.assertIn("maxResults=5", calls[0].full_url)


if __name__ == "__main__":
    unittest.main()
