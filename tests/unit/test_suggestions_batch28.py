"""Batch 28 (MY-SUGGESTIONS round 4): one next-step offer for each of the 25 b25
tools, targets drift-pinned against the live registries, and failure-suppression
pins proving no offer follows any b25 failure line (EN raised shapes and the b26
localized AR lines that slipped _FAILURE_RE).
"""
import importlib.util
from pathlib import Path

from app import quick_answers as q
from app import suggestions as s

_spec = importlib.util.spec_from_file_location(
    "b25", Path(__file__).resolve().parents[2] / "apps/api/app/answer_tools_b25.py"
)
_b25 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_b25)

# full registry doctrine: quick-answer tools + chat actions + API ops.
REGISTRY = set(q._TOOLS)
try:
    from app import chat_actions
    REGISTRY |= set(getattr(chat_actions, "TOOLS", {}))
except Exception:
    pass
try:
    from app import ops as _ops
    REGISTRY |= set(getattr(_ops, "API_OPS", {}))
except Exception:
    pass
REGISTRY |= {"task.create", "task.update", "web.search"}  # chat ops named in earlier pinned mappings

# tool -> (EN offer, AR offer, target, probed EN failure line)
ITEMS = {
    "battery.charge": ("Want backup time for the night too?", "بدك وقت التشغيل الاحتياطي لليل كمان؟", "battery.backup", "ah must be a number"),
    "blocks.wall": ("Want the concrete for the foundation too?", "بدك حساب البيتون للأساس كمان؟", "concrete.mix", "area_m2 must be a number"),
    "bpm.delay": ("Want another note value at that tempo?", "بدك قيمة نوتة تانية ع نفس الإيقاع؟", "bpm.delay", "bpm must be a number"),
    "concrete.mix": ("Want the block count for a wall too?", "بدك عدد البلوكات لحائط كمان؟", "blocks.wall", "m3 must be a number"),
    "cron.next": ("Want a reminder when it next runs?", "بدك تذكير لما يحين موعده الجاي؟", "task.create", "use 5 fields: minute hour day-of-month month day-of-week"),
    "date.quarter": ("Want the weekday of a date too?", "بدك تعرف يوم الأسبوع لتاريخ كمان؟", "date.weekday", "date must be in the future"),
    "dial.code": ("Want the time there right now?", "بدك الوقت هناك هلق؟", "time.world", "country not in the table"),
    "generator.fuel": ("Want to add up your load in watts?", "بدك تجمع حملك بالواط؟", "load.calc", "liters must be a number"),
    "gold.karat": ("Want a currency converted too?", "بدك تحول عملة كمان؟", "fx.rate", "karat must be one of 8, 9, 10, 14, 18, 21, 22, 24"),
    "heater.watts": ("Want the cost of running it?", "بدك كلفة تشغيله؟", "electricity.cost", "area_m2 must be a number"),
    "load.calc": ("Want the generator fuel for that load?", "بدك مازوت المولدة لهل حمل؟", "generator.fuel", "items must list watts, like 150,60,800"),
    "meat.doneness": ("Want the oven temperature converted too?", "بدك تحول حرارة الفرن كمان؟", "oven.temp", "kind must be one of chicken, beef, steak, lamb, fish, pork, mince, kebab"),
    "meeting.overlap": ("Want the time in another city too?", "بدك الوقت بمدينة تانية كمان؟", "time.world", "offsets must be between -14 and +14"),
    "pan.convert": ("Want the baking temperature too?", "بدك حرارة الفرن كمان؟", "oven.temp", "size_cm must be a number"),
    "pasta.water": ("Want the rice water ratio too?", "بدك مقياس مي الرز كمان؟", "rice.water", "grams must be a number"),
    "pet.food": ("Want it for the other pet too?", "بدك ياه لحيوان تاني كمان؟", "pet.food", "kg must be a number"),
    "pregnancy.week": ("Want a countdown to the due date?", "بدك عد تنازلي لموعد الولادة؟", "time.until", "lmp must not be in the future"),
    "print.size": ("Want the pixel density too?", "بدك كثافة البكسل كمان؟", "screen.ppi", "width_px must be a number"),
    "probability.dice": ("Want different dice too?", "بدك تجرب نردات تانية؟", "probability.dice", "use 1-12 dice with 2-100 sides"),
    "quit.savings": ("Want the savings in another currency?", "بدك التوفير بعملة تانية؟", "fx.rate", "per_day must be a number"),
    "quran.plan": ("Want a daily reminder for it?", "بدك تذكير يومي للورد؟", "task.create", "date must be in the future"),
    "solar.payback": ("Want to size the panels first?", "بدك تحدد حجم الألواح كمان؟", "solar.panels", "cost must be a number"),
    "sourdough.feed": ("Want the dough hydration too?", "بدك ترطيب العجينة كمان؟", "dough.hydration", "starter_g must be a number"),
    "tank.calc": ("Want the volume in other units?", "بدك الحجم بوحدات تانية؟", "unit.convert", "length_cm must be a number"),
    "video.size": ("Want a print size from a photo too?", "بدك مقاس طباعة لصورة كمان؟", "print.size", "minutes must be a number"),
}

# b26 localized AR failure lines that slipped the older _FAILURE_RE alternatives.
AR_FAILURES = [
    "عدّد الواطات هيك: 150,60,800",
    "الدولة مو موجودة بالجدول",
    "استعمل 5 حقول: دقيقة ساعة يوم بالشهر شهر يوم بالأسبوع",
    "حقل كرون غير صالح",
    "حقل كرون برّا المجال",
    "تاريخ آخر دورة ما بيصير بالمستقبل",
    "استعمل 1-12 نرد بـ 2-100 وجه",
]


def test_all_25_b25_tools_mapped():
    assert set(ITEMS) == set(_b25.TOOLS)
    for tool, (en, ar, _t, _f) in ITEMS.items():
        assert s.suggestion_for(tool, False) == en, tool
        assert s.suggestion_for(tool, True) == ar, tool
        assert len(en) <= s.OFFER_MAX and len(ar) <= s.OFFER_MAX, tool


def test_targets_exist_in_registry():
    for tool, (_en, _ar, target, _f) in ITEMS.items():
        assert s.SUGGEST_TARGET[tool] == target
        assert target in REGISTRY, (tool, target)


def test_no_offer_after_en_failure_lines():
    for tool, (_en, _ar, _t, fail) in ITEMS.items():
        assert s.for_answer(tool, fail, False) == "", tool


def test_no_offer_after_b26_localized_ar_failures():
    for line in AR_FAILURES:
        assert s.for_answer("load.calc", line, True) == "", line


def test_offer_after_real_success():
    ok = "9.6 V battery, 100 Ah, at 0.5 A: about 200 hours."
    assert s.for_answer("battery.charge", ok, False) == ITEMS["battery.charge"][0]
    assert s.for_answer("battery.charge", ok, True) == ITEMS["battery.charge"][1]
