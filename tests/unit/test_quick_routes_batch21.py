import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT_DIR / _pkg))

from app import quick_answers as q  # noqa: E402


def test_weather_levantine_prefixes_and_adjectives():
    assert q.route("كيفك الطقس بحمص") == ("weather.now", {"place": "حمص"})
    assert q.route("بدي اعرف الطقس بحلب") == ("weather.now", {"place": "حلب"})
    assert q.route("الجو حار بدمشق؟") == ("weather.now", {"place": "دمشق"})


def test_places_starting_with_ba_are_kept():
    assert q.route("الطقس بيروت") == ("weather.now", {"place": "بيروت"})
    assert q.route("طقس بغداد") == ("weather.now", {"place": "بغداد"})
    assert q.route("اوقات الصلاة بيروت") == ("prayer.times", {"city": "بيروت", "country": "Lebanon"})


def test_week_forecast_phrasings():
    assert q.route("طقس الاسبوع القادم بحلب") == ("weather.forecast", {"place": "حلب", "days": 3})
    assert q.route("weather this week in homs") == ("weather.forecast", {"place": "homs", "days": 3})


def test_prayer_by_name_of_prayer():
    assert q.route("وقت صلاة المغرب بدمشق")[1]["country"] == "Syria"
    assert q.route("متى اذان الفجر بدمشق")[0] == "prayer.times"
    assert q.route("الصلاة في حلب")[1]["city"] == "حلب"


def test_todays_date():
    for t in ["today's date", "شو تاريخ اليوم", "التاريخ اليوم"]:
        assert q.route(t) == ("date.weekday", {"date": "today"})


def test_office_holder_questions_not_wiki_titles():
    assert q.route("who is the president of syria") is None
    assert q.route("من هو رئيس سوريا") is None
    assert q.route("who was Albert Einstein")[0] == "wiki.summary"


def test_fx_how_much_prefix():
    assert q.route("how much is 1 btc in eur") == ("fx.rate", {"amount": "1", "from": "btc", "to": "eur"})
