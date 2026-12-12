import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT_DIR / _pkg))

from app import quick_answers as q  # noqa: E402


def test_weekday_routes():
    assert q.route("what day is 2026-12-25") == ("date.weekday", {"date": "2026-12-25"})
    assert q.route("what day is it today") == ("date.weekday", {"date": "today"})
    assert q.route("اي يوم اليوم") == ("date.weekday", {"date": "today"})
    assert q.route("شو يوم بكرا") == ("date.weekday", {"date": "tomorrow"})
    assert q.route("اي يوم 25/12/2026") == ("date.weekday", {"date": "25/12/2026"})


def test_weekday_answers_exact():
    assert q.answer("what day is 2026-12-25") == "2026-12-25 is a Friday"
    assert q.answer("اي يوم 2026-12-25") == "2026-12-25 هو يوم الجمعة"


def test_until_routes_normalize_dates():
    assert q.route("how many days until 2027-01-01") == ("time.until", {"when": "2027-01-01", "tz": "Asia/Damascus"})
    assert q.route("كم يوم باقي على 1/1/2027")[1]["when"] == "2027-01-01"
    assert q.route("days until 5.3.2030")[1]["when"] == "2030-03-05"


def test_until_answer_languages():
    assert q.answer("how many days until 2999-01-01").startswith("in: ")
    assert q.answer("كم يوم باقي على 2999-01-01").startswith("باقي ")
    assert q.answer("كم يوم باقي على 2000-01-01") is None or q.answer("كم يوم باقي على 2000-01-01").startswith("مضى ")


def test_bad_dates_fall_through():
    assert q.answer("what day is 2026-13-45") is None
