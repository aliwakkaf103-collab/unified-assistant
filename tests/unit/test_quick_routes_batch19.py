import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT_DIR / _pkg))

from app import quick_answers as q  # noqa: E402


def test_tomorrow_and_rain_go_to_forecast():
    for t, place in [("الطقس غدا بدمشق", "دمشق"), ("طقس بكرا بحلب", "حلب"), ("weather tomorrow in paris", "paris"),
                     ("هل ستمطر غدا في دمشق", "دمشق"), ("will it rain tomorrow in london", "london")]:
        assert q.route(t) == ("weather.forecast", {"place": place, "days": 2}), t


def test_fx_without_amount_and_symbols():
    assert q.route("سعر اليورو بالدولار")[1] == {"amount": "1", "from": "يورو", "to": "دولار"}
    assert q.route("euro to dollar")[0] == "fx.rate"
    assert q.route("100$ to eur") == ("fx.rate", {"amount": "100", "from": "usd", "to": "eur"})
    assert q.route("50 € بالدولار")[1]["from"] == "eur"
    assert q.route("paris to london") is None


def test_crypto_tails():
    assert q.route("سعر البيتكوين اليوم") == ("crypto.price", {"coin": "بيتكوين"})
    assert q.route("bitcoin price in usd") == ("crypto.price", {"coin": "bitcoin"})


def test_percent_and_unit_phrasings():
    assert q.route("what is 15% of 200") == ("percent.calc", {"kind": "of", "x": "15", "y": "200"})
    assert q.route("كم يساوي 15% من 200")[0] == "percent.calc"
    assert q.route("كم ميل في 10 كم") == ("unit.convert", {"value": "10", "from": "km", "to": "mi"})


def test_price_and_news_are_not_wiki():
    assert q.route("ما هو سعر الذهب اليوم") is None
    assert q.route("what is the price of gold") is None
    assert q.route("what is latest news") is None
    assert q.route("what is photosynthesis")[0] == "wiki.summary"
