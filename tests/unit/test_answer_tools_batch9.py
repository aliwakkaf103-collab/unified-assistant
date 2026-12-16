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


def r(tool, **a):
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

class TestBatch9(unittest.TestCase):
    def test_registered_and_in_prompt(self):
        names = ["hijri.convert", "time.add", "time.diff", "duration.format", "bytes.convert", "compound.interest", "discount.calc",
                 "margin.calc", "speed.calc", "bmi.calc", "gcd.lcm", "prime.next", "fib.nth", "combinatorics.calc", "quadratic.solve",
                 "geometry.calc", "text.case", "text.extract", "list.unique", "number.words", "base64.codec", "color.convert",
                 "ip.cidr", "luhn.check", "week.number"]
        self.assertEqual(len(names), 25)
        for n in names:
            self.assertIn(n, at.TOOLS)
            self.assertIn(n, chat_actions.TOOLS)
            _assert_discoverable(self, n)
        self.assertLess(len(phone_nl._SYSTEM), answer_quality.PROMPT_BUDGET)

    def test_hijri(self):
        self.assertIn("1 Ramadan 1445", r("hijri.convert", date="2024-03-11"))
        self.assertIn("2024-03-11", r("hijri.convert", hijri="1445-09-01"))
        self.assertIn("hijri must", r("hijri.convert", hijri="soon"))

    def test_times(self):
        self.assertIn("= 02:15 (+1 day)", r("time.add", time="23:30", duration="2h45m"))
        self.assertIn("= 08:00", r("time.add", time="09:00", duration="-60"))
        self.assertIn("8h 30m", r("time.diff", **{"from": "22:00", "to": "06:30"}))
        self.assertIn("HH:MM", r("time.diff", **{"from": "25:00", "to": "06:30"}))
        self.assertIn("1d 2h 3m 4s", r("duration.format", seconds=93784))
        self.assertIn("0s", r("duration.format", seconds=0))

    def test_bytes(self):
        self.assertIn("1073.74 mb", r("bytes.convert", value=1, **{"from": "gib", "to": "mb"}))
        self.assertIn("units:", r("bytes.convert", value=1, **{"from": "x", "to": "mb"}))

    def test_money(self):
        self.assertIn("1,647.01", r("compound.interest", principal=1000, annual_rate_percent=5, years=10))
        self.assertIn("165.00", r("discount.calc", price=200, discount_percent=25, tax_percent=10))
        self.assertIn("out of range", r("discount.calc", price=200, discount_percent=150))
        self.assertIn("margin 40.00%", r("margin.calc", cost=60, price=100))
        self.assertIn("markup 66.67%", r("margin.calc", cost=60, price=100))

    def test_speed_bmi(self):
        self.assertIn("2.5 hours", r("speed.calc", distance=150, speed=60))
        self.assertIn("speed = 50", r("speed.calc", distance=100, hours=2))
        self.assertIn("distance = 120", r("speed.calc", hours=2, speed=60))
        self.assertIn("exactly two", r("speed.calc", distance=1))
        self.assertIn("BMI 22.9", r("bmi.calc", kg=70, cm=175))

    def test_number_theory(self):
        self.assertEqual(r("gcd.lcm", values="12,18,30"), "gcd = 6, lcm = 180")
        self.assertIn("101", r("prime.next", n=100))
        self.assertIn("354224848179261915075", r("fib.nth", n=100))
        self.assertIn("C(10,3) = 120", r("combinatorics.calc", kind="ncr", n=10, k=3))
        self.assertIn("P(5,2) = 20", r("combinatorics.calc", kind="npr", n=5, k=2))
        self.assertIn("2432902008176640000", r("combinatorics.calc", kind="factorial", n=20))
        self.assertIn("k cannot", r("combinatorics.calc", kind="ncr", n=2, k=5))

    def test_algebra_geometry(self):
        self.assertIn("x = 2 and x = 1", r("quadratic.solve", a=1, b=-3, c=2))
        self.assertIn("complex", r("quadratic.solve", a=1, b=0, c=1))
        self.assertIn("double root", r("quadratic.solve", a=1, b=2, c=1))
        self.assertIn("area 12.5664", r("geometry.calc", shape="circle", a=2))
        self.assertIn("area 12", r("geometry.calc", shape="rectangle", a=3, b=4))
        self.assertIn("shape:", r("geometry.calc", shape="blob", a=1, b=1))

    def test_text_lists(self):
        self.assertEqual(r("text.case", text="hello big world", style="camel"), "helloBigWorld")
        self.assertEqual(r("text.case", text="helloBigWorld", style="snake"), "hello_big_world")
        self.assertIn("2 emails: a@b.com, c@d.org", r("text.extract", text="a@b.com c@d.org a@b.com", kind="emails"))
        self.assertIn("none", r("text.extract", text="nothing", kind="urls"))
        self.assertIn("3 unique of 4", r("list.unique", items="a,b,a,c"))
        self.assertIn("one million, two hundred and thirty-four thousand", r("number.words", n=1234567))
        self.assertIn("minus twenty-one", r("number.words", n=-21))

    def test_codecs(self):
        self.assertEqual(r("base64.codec", text="hello"), "aGVsbG8=")
        self.assertEqual(r("base64.codec", text="aGVsbG8=", mode="decode"), "hello")
        self.assertIn("not valid base64", r("base64.codec", text="@@@", mode="decode"))
        self.assertIn("hsl(30, 100%, 50%)", r("color.convert", value="#ff8000"))
        self.assertIn("#ff8000", r("color.convert", value="rgb(255, 128, 0)"))

    def test_network_checks_week(self):
        self.assertIn("254 usable hosts", r("ip.cidr", cidr="192.168.1.0/24"))
        self.assertIn("cidr like", r("ip.cidr", cidr="nope"))
        self.assertIn("passes", r("luhn.check", number="4539 1488 0343 6467"))
        self.assertIn("fails", r("luhn.check", number="4539 1488 0343 6468"))
        self.assertIn("ISO week 50 of 2026, day 341 of 365", r("week.number", date="2026-12-07"))


if __name__ == "__main__":
    unittest.main()
