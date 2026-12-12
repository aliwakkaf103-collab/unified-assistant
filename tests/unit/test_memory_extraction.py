"""Unit tests for chat-to-memory candidate extraction parsing (stage 2)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "apps/api"))

from app.conversations_api import _parse_extraction_json  # noqa: E402


class TestParseExtractionJson(unittest.TestCase):
    def test_valid_list(self) -> None:
        out = _parse_extraction_json(
            '[{"subject": "Coffee", "memory_type": "semantic", "category": "preference", "content": "Ali likes black coffee"}]'
        )
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["subject"], "Coffee")
        self.assertEqual(out[0]["category"], "preference")

    def test_empty_list(self) -> None:
        self.assertEqual(_parse_extraction_json("[]"), [])

    def test_surrounding_prose_is_stripped(self) -> None:
        out = _parse_extraction_json(
            'Sure! Here you go: [{"subject": "S", "content": "C"}] hope this helps'
        )
        self.assertEqual(len(out), 1)

    def test_malformed_json_returns_empty(self) -> None:
        self.assertEqual(_parse_extraction_json("[{not json"), [])
        self.assertEqual(_parse_extraction_json("no brackets at all"), [])
        self.assertEqual(_parse_extraction_json('{"subject": "S"}'), [])

    def test_invalid_enum_values_fall_back(self) -> None:
        out = _parse_extraction_json(
            '[{"subject": "S", "memory_type": "weird", "category": "bogus", "content": "C"}]'
        )
        self.assertEqual(out[0]["memory_type"], "semantic")
        self.assertEqual(out[0]["category"], "fact")

    def test_items_missing_subject_or_content_dropped(self) -> None:
        out = _parse_extraction_json(
            '[{"subject": "", "content": "C"}, {"subject": "S"}, {"subject": "S2", "content": "C2"}]'
        )
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["subject"], "S2")


if __name__ == "__main__":
    unittest.main()
