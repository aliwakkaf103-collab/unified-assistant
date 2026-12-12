"""A literal % in SQL text must survive the qmark to psycopg translation (found on the CI Postgres copy)."""
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "apps/api"))
sys.path.insert(0, str(ROOT_DIR / "packages/contracts"))

from app.db import _translate_qmark_to_pyformat  # noqa: E402


class PercentEscapeTests(unittest.TestCase):
    def test_literal_percent_is_escaped_and_placeholders_kept(self) -> None:
        sql = "SELECT 1 WHERE a = ? AND b NOT LIKE '%handoff_denied%' AND c = ?"
        self.assertEqual(_translate_qmark_to_pyformat(sql), "SELECT 1 WHERE a = %s AND b NOT LIKE '%%handoff_denied%%' AND c = %s")

    def test_question_mark_inside_literal_is_untouched(self) -> None:
        self.assertEqual(_translate_qmark_to_pyformat("SELECT '?' , ?"), "SELECT '?' , %s")


if __name__ == "__main__":
    unittest.main()
