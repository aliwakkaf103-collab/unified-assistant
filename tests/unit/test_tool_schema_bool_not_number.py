from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from providers.tool_gateway import validate_json_schema  # noqa: E402

SCHEMA = {"type": "object", "properties": {"n": {"type": "integer"}, "x": {"type": "number"}, "f": {"type": "boolean"}}}


class TestBoolNotNumber(unittest.TestCase):
    def test_bool_rejected_for_integer_and_number(self):
        self.assertTrue(validate_json_schema({"n": True}, SCHEMA))
        self.assertTrue(validate_json_schema({"x": False}, SCHEMA))

    def test_real_numbers_and_booleans_still_valid(self):
        self.assertEqual(validate_json_schema({"n": 3, "x": 2.5, "f": True}, SCHEMA), [])

    def test_non_bool_for_boolean_rejected(self):
        self.assertTrue(validate_json_schema({"f": 1}, SCHEMA))


if __name__ == "__main__":
    unittest.main()
