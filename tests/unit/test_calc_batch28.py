import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT_DIR / _pkg))

from app import quick_answers as q  # noqa: E402


def test_days_between_dates():
    assert q.answer("days between 2026-01-01 and 2026-03-01") == "59 days between 2026-01-01 and 2026-03-01."
    assert q.answer("كم يوم بين 1 يناير و 1 مارس").startswith("59 يوم")
    assert q.answer("how many days between march 1 and april 1").startswith("31 days")
    assert q.answer("days between 2026-02-30 and 2026-03-01") is None


def test_average_split_tip():
    assert q.answer("average of 4, 8, 15") == "Average = 9"
    assert q.answer("متوسط 4 8 15") == "المتوسط = 9"
    assert q.answer("average of 5") is None
    assert q.answer("split 120 between 4") == "30 each"
    assert q.answer("قسم 120 على 4") == "لكل واحد: 30"
    assert q.answer("tip 15% of 60") == "Tip 9, total 69"
    assert q.answer("what's a 20% tip on 85") == "Tip 17, total 102"


def test_sun_without_place_uses_damascus_not_a_junk_place():
    for t in ["when is sunset", "متى تغرب الشمس", "غروب الشمس"]:
        assert q.route(t) == ("sun.times", {"place": "damascus"}), t
    assert q.route("sunset in homs")[1]["place"] == "homs"
