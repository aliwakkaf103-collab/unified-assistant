import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT_DIR / _pkg))

from app import quick_answers as q  # noqa: E402


def test_named_countdowns():
    assert "Christmas" in q.answer("how many days until christmas")
    assert "رأس السنة" in q.answer("كم يوم باقي على راس السنة")
    assert "عيد الميلاد" in q.answer("كم يوم باقي على الميلاد")


def test_next_weekday():
    assert "Friday" in q.answer("how long until friday")
    assert "الجمعة" in q.answer("كم باقي على الجمعة")


def test_age_bmi_temp():
    assert "depending on your birthday" in q.answer("how old am i if born in 2000")
    assert "حسب يوم ميلادك" in q.answer("كم عمري اذا ولدت سنة 2000")
    assert q.answer("how old am i if born in 1850") is None
    assert q.answer("bmi 70 kg 175 cm") == "BMI 22.9 (normal, WHO ranges)."
    # batch 20: unit.convert answers now carry the approved follow-up offer.
    assert q.answer("30 درجة مئوية بالفهرنهايت") == "30 C = 86 F\nبدك تحول وحدة أو قيمة تانية؟"


def test_duration_facts():
    assert q.answer("how many hours in a week") == "168 hours in 1 week"
    assert q.answer("كم ساعة في اليوم").startswith("24")
    assert q.answer("how many days in a year") == "365 days in 1 year"
    # batch 20: unit.convert answers now carry the approved follow-up offer.
    assert q.answer("how many cm in an inch") == "1 in = 2.54 cm\nWant another unit or value?"
    assert q.answer("how many minutes in a century") is None
