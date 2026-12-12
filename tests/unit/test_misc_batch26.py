import sys
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT_DIR / _pkg))

from app import quick_answers as q  # noqa: E402


def test_year_month_dates():
    assert q.answer("what year is it").isdigit()
    assert q.answer("في اي شهر نحن").split()[-1].isdigit()
    assert "(" in q.answer("what's the date tomorrow")
    assert q.answer("شو تاريخ امس").count("-") == 2


def test_is_today_weekday_both_languages():
    r = q.answer("is today friday")
    assert r.startswith(("Yes", "No"))
    ar = q.answer("هل اليوم الاثنين")
    assert ar.startswith(("نعم", "لا")) and "اليوم" in ar


def test_days_in_month():
    assert q.answer("how many days in february").endswith(("28 days.", "29 days."))
    assert "شباط" in q.answer("كم يوم في شباط")
    assert q.answer("how many days in the year") is None


def test_coin_and_dice():
    with mock.patch("random.choice", return_value="Heads"):
        assert q.answer("flip a coin") == "Heads"
    assert q.answer("ارمي نرد") in {"1", "2", "3", "4", "5", "6"}
    assert q.answer("اقلب عملة") in {"صورة", "كتابة"}


def test_weather_like_in_place_tomorrow():
    assert q.route("what's the weather like in damascus tomorrow") == ("weather.forecast", {"place": "damascus", "days": 2})
