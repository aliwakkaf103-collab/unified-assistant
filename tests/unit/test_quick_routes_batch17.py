import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT_DIR / _pkg))

from app import live_tools, quick_answers as q  # noqa: E402


def test_fx_pair_and_bkam():
    assert q.route("usd to syp") == ("fx.rate", {"amount": "1", "from": "usd", "to": "syp"})
    assert q.route("1 يورو بكم دولار")[1] == {"amount": "1", "from": "يورو", "to": "دولار"}
    assert q.route("100 دولار بكم ليرة")[1]["amount"] == "100"


def test_prayer_city_only():
    assert q.route("اوقات الصلاة بدمشق") == ("prayer.times", {"city": "دمشق", "country": "Syria"})
    assert q.route("prayer times in Aleppo") == ("prayer.times", {"city": "aleppo", "country": "Syria"})
    assert q.route("prayer times in Atlantis") is None
    assert q.route("prayer times in Aleppo, Syria")[1]["country"] == "syria"


def test_temperature_and_sun():
    assert q.route("temperature in london") == ("weather.now", {"place": "london"})
    assert q.route("درجة الحرارة في دمشق") == ("weather.now", {"place": "دمشق"})
    assert q.route("sunrise in damascus") == ("sun.times", {"place": "damascus"})
    assert q.route("متى تشرق الشمس بدمشق") == ("sun.times", {"place": "دمشق"})
    assert q.route("غروب الشمس بحلب") == ("sun.times", {"place": "حلب"})


def test_coins_ar():
    assert q.route("سعر الايثريوم") == ("crypto.price", {"coin": "ايثريوم"})
    assert live_tools._COINS["ايثريوم"] == "ethereum"


def test_wiki_title_keeps_spelling():
    assert q.route("ما هي القاهرة") == ("wiki.summary", {"title": "القاهرة"})
    assert q.route("who is Messi") == ("wiki.summary", {"title": "Messi"})
