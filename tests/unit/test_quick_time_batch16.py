import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT_DIR / _pkg))

from app import brain, quick_answers as q  # noqa: E402


def test_tz_names_cover_cities_ar_en():
    assert brain.resolve_tz("Beirut") == "Asia/Beirut"
    assert brain.resolve_tz("بيروت") == "Asia/Beirut"
    assert brain.resolve_tz("hong kong") == "Asia/Hong_Kong"


def test_time_route_en_ar():
    assert q.route("what time is it in Tokyo") == ("time.world", {"zones": "Asia/Tokyo"})
    assert q.route("time in new york") == ("time.world", {"zones": "America/New_York"})
    assert q.route("الساعة كم في طوكيو") == ("time.world", {"zones": "Asia/Tokyo"})
    assert q.route("كم الساعة ببيروت") == ("time.world", {"zones": "Asia/Beirut"})
    assert q.route("الساعة كم بدبي") == ("time.world", {"zones": "Asia/Dubai"})


def test_time_answer_and_fallthrough():
    assert q.answer("what time is it in Tokyo").startswith("Asia/Tokyo: ")
    assert q.route("what time is it in narnia") is None
