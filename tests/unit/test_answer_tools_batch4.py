from __future__ import annotations

import re

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import answer_tools as at  # noqa: E402
from app import answer_quality, chat_actions, phone_nl  # noqa: E402


def r(tool: str, **a: object) -> str:
    return at.run(tool, a)



def _assert_discoverable(case, name):
    # batch 25: slim family lines print the prefix once ("date: add(...)" instead of
    # "date: date.add(...)"), so a non-core tool shows as its family line plus bare name.
    from app import brain_catalog, phone_nl
    if name in brain_catalog.CORE_SET:
        case.assertIn(name, phone_nl._SYSTEM, name)
    else:
        fam, rest = name.split(".", 1)
        case.assertIn(fam + ": ", phone_nl._SYSTEM, name)
        case.assertRegex(phone_nl._SYSTEM, re.escape(fam) + r": [^;]*\b" + re.escape(rest), name)

class TestAnswerTools(unittest.TestCase):
    def test_registered_everywhere(self) -> None:
        self.assertEqual(len(at.TOOLS), 188)  # 163 through b22 (b21's 25 + news.headlines), +25 in b25
        for name in at.TOOLS:
            self.assertIn(name, chat_actions.TOOLS)
            self.assertTrue(chat_actions.valid({"tool": name, "args": {}}))
            self.assertFalse(chat_actions.needs_confirm([{"tool": name, "args": {}}]))
            _assert_discoverable(self, name)
        self.assertLess(len(phone_nl._SYSTEM), answer_quality.PROMPT_BUDGET)

    def test_dispatch_through_run_call(self) -> None:
        self.assertIn("100 C", chat_actions.run_call(None, None, {"tool": "unit.convert", "args": {"value": 212, "from": "f", "to": "c"}}))  # type: ignore[arg-type]

    def test_unit_convert(self) -> None:
        self.assertEqual(r("unit.convert", value=1, **{"from": "km", "to": "m"}), "1 km = 1000 m")
        self.assertIn("100 C", r("unit.convert", value=212, **{"from": "f", "to": "c"}))
        self.assertIn("62.1371 mi", r("unit.convert", value=100, **{"from": "km", "to": "mi"}))
        self.assertIn("cannot convert", r("unit.convert", value=1, **{"from": "kg", "to": "m"}))
        self.assertIn("unknown unit", r("unit.convert", value=1, **{"from": "zz", "to": "m"}))
        self.assertIn("must be a number", r("unit.convert", value="x", **{"from": "m", "to": "km"}))

    def test_tz_convert(self) -> None:
        self.assertIn("2026-12-07 10:00", r("tz.convert", time="2026-12-07 13:00", **{"from": "Asia/Damascus", "to": "UTC"}))
        self.assertIn("unknown time zone", r("tz.convert", time="2026-12-07 13:00", **{"from": "Mars/Base", "to": "UTC"}))
        self.assertIn("must be", r("tz.convert", time="13:00"))

    def test_date_add(self) -> None:
        self.assertIn("= 2027-02-28 (Sunday)", r("date.add", date="2026-12-31", months=2))
        self.assertIn("= 2026-12-21 (Monday)", r("date.add", date="2026-12-07", weeks=2))
        self.assertIn("= 2026-12-06", r("date.add", date="2026-12-07", days=-1))
        self.assertIn("use a date like", r("date.add", date="soon"))

    def test_date_weekday(self) -> None:
        self.assertEqual(r("date.weekday", date="2026-12-07"), "2026-12-07 is a Monday")

    def test_date_workdays(self) -> None:
        self.assertIn("5 working days", r("date.workdays", **{"from": "2026-12-07", "to": "2026-12-13"}))
        self.assertIn("5 working days", r("date.workdays", **{"from": "2026-12-06", "to": "2026-12-12", "weekend": "fri-sat"}))
        self.assertIn("too long", r("date.workdays", **{"from": "2000-01-01", "to": "2026-01-01"}))

    def test_text_count(self) -> None:
        self.assertEqual(r("text.count", text="a b\nc"), "5 characters, 3 words, 2 lines")
        self.assertEqual(r("text.count", text=""), "0 characters, 0 words, 0 lines")

    def test_list_sort(self) -> None:
        self.assertEqual(r("list.sort", items="10, 9, 100"), "9, 10, 100")
        self.assertEqual(r("list.sort", items=["b", "A", "c"], order="desc"), "c, b, A")
        self.assertIn("non-empty", r("list.sort", items=[]))

    def test_percent_calc(self) -> None:
        self.assertEqual(r("percent.calc", kind="of", x=15, y=200), "15% of 200 = 30")
        self.assertEqual(r("percent.calc", kind="change", x=50, y=75), "from 50 to 75 is 50%")
        self.assertEqual(r("percent.calc", kind="is", x=1, y=4), "1 is 25% of 4")
        self.assertIn("cannot", r("percent.calc", kind="change", x=0, y=5))
        self.assertIn("kind must", r("percent.calc", kind="zz", x=1, y=1))

    def test_stats_summary(self) -> None:
        self.assertIn("mean 2, median 2", r("stats.summary", values=[1, 2, 3]))
        self.assertIn("n 3", r("stats.summary", values="1, 2 3"))
        self.assertIn("must be", r("stats.summary", values=["a"]))
        self.assertIn("stdev 0", r("stats.summary", values=[5]))

    def test_base_convert(self) -> None:
        self.assertIn("= ff (base 16)", r("base.convert", value="255", from_base=10, to_base=16))
        self.assertIn("= 1010 (base 2)", r("base.convert", value="10", from_base=10, to_base=2))
        self.assertIn("not valid", r("base.convert", value="9", from_base=8, to_base=2))
        self.assertIn("2 to 36", r("base.convert", value="1", from_base=1, to_base=2))

    def test_hash_digest(self) -> None:
        self.assertEqual(r("hash.digest", text="abc", algo="md5"), "md5: 900150983cd24fb0d6963f7d28e17f72")
        self.assertTrue(r("hash.digest", text="abc").startswith("sha256: ba7816bf"))
        self.assertIn("algo must", r("hash.digest", text="x", algo="crc"))

    def test_uuid_new(self) -> None:
        a, b = r("uuid.new"), r("uuid.new")
        self.assertNotEqual(a, b)
        self.assertRegex(a, r"^[0-9a-f-]{36}$")

    def test_random_number(self) -> None:
        for _ in range(20):
            self.assertIn(int(r("random.number", min=3, max=5)), (3, 4, 5))
        self.assertIn("at most", r("random.number", min=9, max=1))

    def test_random_pick(self) -> None:
        self.assertIn(r("random.pick", items="a, b, c"), ("a", "b", "c"))
        self.assertIn("non-empty", r("random.pick", items=""))

    def test_text_slug(self) -> None:
        self.assertEqual(r("text.slug", text="Hello, World! 2026"), "hello-world-2026")
        self.assertIn("nothing left", r("text.slug", text="مرحبا"))

    def test_json_format(self) -> None:
        self.assertEqual(r("json.format", text='{"b":1,"a":2}'), '{\n  "a": 2,\n  "b": 1\n}')
        self.assertIn("invalid JSON", r("json.format", text="{bad"))

    def test_regex_test(self) -> None:
        self.assertEqual(r("regex.test", pattern=r"\d+", text="a1 b22"), "2 match(es): 1, 22")
        self.assertIn("bad pattern", r("regex.test", pattern="[", text="x"))
        self.assertIn("without repeated groups", r("regex.test", pattern="(a|aa)+$", text="a" * 40))

    def test_age_calc(self) -> None:
        self.assertIn("22 years old on 2026-12-07", r("age.calc", birthdate="2004-05-16", on="2026-12-07"))
        self.assertIn("21 years old", r("age.calc", birthdate="2004-12-08", on="2026-12-07"))
        self.assertIn("future", r("age.calc", birthdate="2030-01-01", on="2026-01-01"))

    def test_loan_payment(self) -> None:
        self.assertIn("monthly payment 599.55", r("loan.payment", principal=100000, annual_rate_percent=6, months=360))
        self.assertIn("monthly payment 100.00", r("loan.payment", principal=1200, annual_rate_percent=0, months=12))
        self.assertIn("positive", r("loan.payment", principal=0, annual_rate_percent=1, months=1))

    def test_split_bill(self) -> None:
        self.assertEqual(r("split.bill", total=100, people=4, tip_percent=20), "total with tip 120.00, each of 4 pays 30.00")
        self.assertIn("at least 1", r("split.bill", total=10, people=0))

    def test_text_dedupe(self) -> None:
        self.assertEqual(r("text.dedupe", text="a\nA\nb\n\nb"), "a\nb")

    def test_time_until(self) -> None:
        self.assertIn("in:", r("time.until", when="2999-01-01"))
        self.assertIn("ago", r("time.until", when="2000-01-01 00:00"))
        self.assertIn("must be", r("time.until", when="tomorrow"))

    def test_calendar_month(self) -> None:
        out = r("calendar.month", year=2026, month=12)
        self.assertIn("December 2026", out)
        self.assertIn(" 7  8", out)
        self.assertIn("month 1-12", r("calendar.month", year=2026, month=13))

    def test_date_next_weekday(self) -> None:
        self.assertEqual(r("date.next_weekday", weekday="friday", **{"from": "2026-12-07"}), "next friday after 2026-12-07 is 2026-12-11 (in 4 days)")
        self.assertIn("is 2026-12-14 (in 7 days)", r("date.next_weekday", weekday="Mon", **{"from": "2026-12-07"}))
        self.assertIn("weekday must be", r("date.next_weekday", weekday="funday"))

    def test_time_world(self) -> None:
        out = r("time.world", zones="UTC, Asia/Tokyo")
        self.assertEqual(len(out.splitlines()), 2)
        self.assertTrue(out.startswith("UTC: "))
        self.assertEqual(len(r("time.world").splitlines()), 5)
        self.assertIn("unknown time zone", r("time.world", zones="Nowhere/Land"))

    def test_roman_convert(self) -> None:
        self.assertEqual(r("roman.convert", value="1994"), "1994 = MCMXCIV")
        self.assertEqual(r("roman.convert", value="MCMXCIV"), "MCMXCIV = 1994")
        self.assertIn("give a number", r("roman.convert", value="IIII"))
        self.assertIn("1-3999", r("roman.convert", value="4000"))

    def test_number_factors(self) -> None:
        self.assertEqual(r("number.factors", n=360), "360 = 2 x 2 x 2 x 3 x 3 x 5")
        self.assertEqual(r("number.factors", n=97), "97 is prime")
        self.assertIn("2 to 1e12", r("number.factors", n=1))


if __name__ == "__main__":
    unittest.main()
