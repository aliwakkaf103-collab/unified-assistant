import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT_DIR / _pkg))

from app import quick_answers as q


def test_unit_en():
    # batch 20: unit.convert answers now carry the approved follow-up offer.
    assert q.answer("convert 10 km to miles") == "10 km = 6.21371 mi\nWant another unit or value?"
    assert q.answer("5 kg in lbs").startswith("5 kg = 11.0231")


def test_unit_ar():
    assert "mi" in q.answer("حول ١٠ كم الى ميل")
    assert q.route("100 c to f") == ("unit.convert", {"value": "100", "from": "c", "to": "f"})


def test_unit_unknown_falls_through():
    assert q.answer("10 apples to pears") is None
    assert q.answer("10 km to kg") is None


def test_percent():
    assert q.answer("20% of 150") == "20% of 150 = 30"
    assert q.answer("٢٠٪ من 150") == "20% of 150 = 30"


def test_calc():
    assert q.answer("12*7") == "12*7 = 84"
    assert q.answer("(3+4)/2") == "(3+4)/2 = 3.5"
    assert q.answer("2^10") == "2^10 = 1024"
    assert q.answer("what is 5 x 6") == "5 x 6 = 30"


def test_calc_safe():
    assert q.answer("9**9**9") is None
    assert q.answer("1/0") is None
    assert q.answer("2024-12-07") is None
    assert q.answer("123") is None
