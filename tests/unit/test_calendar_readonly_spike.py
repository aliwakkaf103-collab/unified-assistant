"""G07 spike: read-only calendar fetch degrades safely and normalizes events."""
from __future__ import annotations

import io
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

from app.services import calendar_readonly as cal  # noqa: E402


class _FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._body = json.dumps(payload).encode()

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args) -> None:
        return None


class TestCalendarReadonlySpike(unittest.TestCase):
    def test_no_connection_returns_empty(self) -> None:
        with patch.object(cal, "calendar_connection_token", return_value=None):
            self.assertEqual(cal.list_upcoming_events(object()), [])

    def test_events_normalized(self) -> None:
        payload = {
            "items": [
                {
                    "id": "e1",
                    "summary": "Standup",
                    "start": {"dateTime": "2026-12-03T09:00:00Z"},
                    "end": {"dateTime": "2026-12-03T09:15:00Z"},
                    "location": "Meet",
                },
                {
                    "id": "e2",
                    "start": {"date": "2026-12-04"},
                    "end": {"date": "2026-12-05"},
                },
            ]
        }
        with patch.object(cal, "calendar_connection_token", return_value="tok"), \
             patch("urllib.request.urlopen", return_value=_FakeResponse(payload)):
            events = cal.list_upcoming_events(object())
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["summary"], "Standup")
        self.assertEqual(events[0]["location"], "Meet")
        # missing summary/dateTime fall back safely
        self.assertEqual(events[1]["summary"], "(no title)")
        self.assertEqual(events[1]["start"], "2026-12-04")

    def test_api_error_returns_empty(self) -> None:
        with patch.object(cal, "calendar_connection_token", return_value="tok"), \
             patch("urllib.request.urlopen", side_effect=OSError("boom")):
            self.assertEqual(cal.list_upcoming_events(object()), [])

    def test_query_is_readonly_get_with_time_bounds(self) -> None:
        captured = {}

        def fake_urlopen(req, timeout=0):
            captured["url"] = req.full_url
            captured["method"] = req.get_method()
            return _FakeResponse({"items": []})

        with patch.object(cal, "calendar_connection_token", return_value="tok"), \
             patch("urllib.request.urlopen", side_effect=fake_urlopen):
            cal.list_upcoming_events(object(), hours_ahead=48)
        self.assertEqual(captured["method"], "GET")
        self.assertIn("timeMin=", captured["url"])
        self.assertIn("timeMax=", captured["url"])
        self.assertIn("singleEvents=true", captured["url"])


if __name__ == "__main__":
    unittest.main()
