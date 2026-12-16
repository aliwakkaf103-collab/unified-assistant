import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT_DIR / _pkg))

from app import quick_answers as q  # noqa: E402


def test_bare_time_question_uses_local_zone():
    for t in ["what time is it", "كم الساعة", "الساعة كم الان", "قديش الساعة هلق", "current time"]:
        r = q.answer(t)
        assert r and r.startswith("Asia/Damascus:"), t


def test_day_today():
    for t in ["what day is it", "شو اليوم", "اي يوم اليوم"]:
        assert q.route(t) == ("date.weekday", {"date": "today"}), t


def test_how_are_you_and_news_suffix_bug():
    assert q.answer("كيف حالك").startswith("الحمد لله")
    assert q.answer("how are you") == "Doing well, thanks. How can I help?"
    assert q.answer("شو اخبارك").startswith("الحمد لله")
    assert q.route("شو اخبارك") != ("news.headlines", {"topic": "ك"})
    assert q.route("شو اخبار سوريا")[0] == "news.headlines"


def test_tomorrow_suffix_weather():
    assert q.route("طقس حلب غدا") == ("weather.forecast", {"place": "aleppo", "days": 2}) or q.route("طقس حلب غدا")[0] == "weather.forecast"
    assert q.route("طقس حلب بكرا")[1]["days"] == 2
    assert q.route("weather in homs tomorrow")[1]["days"] == 2
    assert q.route("طقس حلب")[0] == "weather.now"
