import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT_DIR / _pkg))

from app import live_tools, quick_answers as q  # noqa: E402


def test_power_square_cube_phrasings():
    assert q.answer("what is 2 to the power of 10") == "2 ^ 10 = 1024"
    assert q.answer("what's 7 squared") == "7 ^ 2 = 49"
    assert q.answer("3 cubed") == "3 ^ 3 = 27"
    assert q.answer("مربع 9") == "9 ^ 2 = 81"
    assert q.answer("تكعيب 2") == "2 ^ 3 = 8"


def test_arabic_units_with_article_and_kam_tsawi():
    assert q.route("كم تساوي 10 كيلو بالباوند") == ("unit.convert", {"value": "10", "from": "kg", "to": "lb"})
    assert q.route("كم تساوي 5 ميل بالكيلومتر")[1]["to"] == "km"


def test_currency_names_with_al_on_each_word():
    assert live_tools.cur_code("الليرة التركية") == "TRY"
    assert live_tools.cur_code("الجنيه المصري") == "EGP"
    assert live_tools.cur_code("الليرة السورية") == "SYP"
    assert live_tools.cur_code("usd") == "USD"
