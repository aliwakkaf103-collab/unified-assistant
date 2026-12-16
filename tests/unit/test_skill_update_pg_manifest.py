"""On Postgres a JSONB column reads back as a dict; update_skill re-bound it raw and psycopg raised 'cannot adapt dict'."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from app.helpers import json_param

MAIN = (Path(__file__).resolve().parents[2] / "apps" / "api" / "app" / "skills_api.py").read_text(encoding="utf-8")


class JsonParamTests(unittest.TestCase):
    def test_dict_becomes_json_text(self) -> None:
        self.assertEqual(json.loads(json_param({"name": "س"})), {"name": "س"})
        self.assertIsInstance(json_param({"a": 1}), str)

    def test_list_becomes_json_text(self) -> None:
        self.assertEqual(json_param([1, 2]), "[1, 2]")

    def test_text_and_none_pass_through(self) -> None:
        self.assertEqual(json_param('{"a":1}'), '{"a":1}')
        self.assertIsNone(json_param(None))

    def test_update_skill_uses_it(self) -> None:
        self.assertIn('json_param(row["manifest"])', MAIN)
        self.assertNotIn('else row["manifest"]', MAIN)


if __name__ == "__main__":
    unittest.main()
