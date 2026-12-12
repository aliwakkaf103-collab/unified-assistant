import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import answer_quality, brain, chat_actions  # noqa: E402

T, O = chat_actions.TOOLS, chat_actions.API_OPS


def calls(*items):
    return brain.normalize_calls(list(items), T, O)


class TestBrainBatch8(unittest.TestCase):
    def test_arabic_digits(self):
        self.assertEqual(brain.normalize_expr("٣+٤"), "3+4")
        self.assertEqual(brain.normalize_expr("۱۲*۲"), "12*2")

    def test_operators(self):
        self.assertEqual(brain.normalize_expr("6 × 7"), "6 * 7")
        self.assertEqual(brain.normalize_expr("8 ÷ 2"), "8 / 2")
        self.assertEqual(brain.normalize_expr("3 x 4"), "3*4")
        self.assertEqual(brain.normalize_expr("2^10"), "2**10")

    def test_decimal_and_thousands(self):
        self.assertEqual(brain.normalize_expr("1,5+2"), "1.5+2")
        self.assertEqual(brain.normalize_expr("1,000+1"), "1000+1")
        self.assertEqual(brain.normalize_expr("٣٫٥*2"), "3.5*2")

    def test_percent_of(self):
        self.assertEqual(brain.normalize_expr("15% of 200"), "((15/100)*200)")
        self.assertEqual(brain.normalize_expr("20% من 50"), "((20/100)*50)")

    def test_calc_end_to_end(self):
        self.assertIn("= 30.0", chat_actions._local_tool("math.calc", {"expr": "15% of 200"}))
        self.assertIn("= 7", chat_actions._local_tool("math.calc", {"expr": "٣+٤"}))
        self.assertIn("= 1024", chat_actions._local_tool("math.calc", {"expr": "2^10"}))

    def test_aliases(self):
        for a, b in (("todo.list", "task.list"), ("task.close", "task.complete"), ("math.eval", "math.calc"),
                     ("datetime.now", "time.now"), ("days.between", "date.diff")):
            self.assertEqual(calls({"tool": a, "args": {}})[0]["tool"], b)

    def test_name_case_and_separators(self):
        self.assertEqual(calls({"tool": "Task_Create", "args": {"title": "x"}})[0]["tool"], "task.create")
        self.assertEqual(calls({"tool": "task-create", "args": {"title": "x"}})[0]["tool"], "task.create")
        c = calls({"tool": "Usage_Get", "args": {}})[0]
        self.assertEqual((c["tool"], c["args"]["op"]), ("api", "usage.get"))

    def test_task_title_aliases(self):
        self.assertEqual(calls({"tool": "task.create", "args": {"name": "buy milk"}})[0]["args"], {"title": "buy milk"})
        self.assertEqual(calls({"tool": "task.create", "args": {"text": "call mom", "priority": 1}})[0]["args"]["title"], "call mom")

    def test_empty_tool_dropped(self):
        self.assertEqual(calls({"tool": "", "args": {}}, {"args": {}}), [])

    def test_huge_arg_clipped(self):
        c = calls({"tool": "task.create", "args": {"title": "a" * 9000}})[0]
        self.assertEqual(len(c["args"]["title"]), 2000)

    def test_clean_say(self):
        self.assertEqual(brain.clean_say("A30: done"), "done")
        self.assertEqual(brain.clean_say('"Adding it."'), "Adding it.")
        self.assertEqual(brain.clean_say("one\n\ntwo"), "one two")

    def test_capabilities_lists_shortcuts(self):
        t = brain.capabilities_text(T, O)
        self.assertIn("/tasks", t)
        self.assertIn("/usage", t)

    def test_parse_date_formats(self):
        from datetime import date
        self.assertEqual(brain.parse_date("2027/01/31"), date(2027, 1, 31))
        self.assertEqual(brain.parse_date("31-01-2027"), date(2027, 1, 31))
        self.assertEqual(brain.parse_date("٣١/٠١/٢٠٢٧"), date(2027, 1, 31))

    def test_parse_date_words(self):
        from datetime import date
        t = date(2026, 12, 7)
        self.assertEqual(brain.parse_date("tomorrow", today=t), date(2026, 12, 8))
        self.assertEqual(brain.parse_date("بكرا", today=t), date(2026, 12, 8))
        self.assertEqual(brain.parse_date("مبارح", today=t), date(2026, 12, 6))
        self.assertEqual(brain.parse_date(None, today=t), t)

    def test_parse_date_errors(self):
        with self.assertRaises(ValueError):
            brain.parse_date("31/02/2027")
        with self.assertRaises(ValueError):
            brain.parse_date("next friday maybe")

    def test_date_diff_today_from_works(self):
        out = chat_actions._local_tool("date.diff", {"from": "today", "to": "tomorrow"})
        self.assertEqual(out.split(" days")[0], "1")
        self.assertIn("date.diff:", chat_actions._local_tool("date.diff", {"from": "x", "to": "today"}))

    def test_tz_names(self):
        self.assertEqual(brain.resolve_tz("New  York"), "America/New_York")
        self.assertEqual(brain.resolve_tz(""), "Asia/Damascus")
        self.assertEqual(brain.resolve_tz("Europe/Rome"), "Europe/Rome")
        self.assertIn("(Europe/London)", chat_actions._local_tool("time.now", {"tz": "london"}))

    def test_answer_tools_accept_words(self):
        from app import answer_tools
        self.assertEqual(answer_tools._date("tomorrow").toordinal() - answer_tools._date("today").toordinal(), 1)
        self.assertEqual(answer_tools._tz("dubai").key, "Asia/Dubai")

    def test_prompt_teaches_new_forms_within_budget(self):
        from app import phone_nl
        self.assertIn("DATES AND PLACES", brain.GUIDE)
        self.assertIn("usage.get", brain.EXAMPLES)
        self.assertIn("30% of 250", brain.EXAMPLES)
        self.assertLess(len(phone_nl._SYSTEM), answer_quality.PROMPT_BUDGET)

    def test_outcome_refused_and_denied(self):
        self.assertEqual(brain.outcome_of(["api.call: denied"]), "failed")
        self.assertEqual(brain.outcome_of(["x.y: refused"]), "failed")
        self.assertEqual(brain.outcome_of(["task.list: 3 tasks"]), "success")


if __name__ == "__main__":
    unittest.main()
