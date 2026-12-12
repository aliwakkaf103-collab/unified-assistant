"""Deterministic next-step suggestions after a successful quick answer (batch 16, items 382-386;
round two in batch 20, items: failure honesty, coverage, observability).

After a tool answers, one short follow-up offer can point the owner at a real next step.
Every mapping names a capability that actually exists; a suggestion is an offer, never a
push, never a claim something was done. At most one per answer, and never after an error.
"""
from __future__ import annotations

import re

# tool -> (English offer, Syrian-Arabic offer). Every target is a real tool or op.
SUGGEST_AFTER: dict[str, tuple[str, str]] = {
    "task.create": ("Want a due date or a priority on it?", "بدك تحددلها موعد أو أولوية؟"),
    "eid.countdown": ("Want a reminder before it?", "بدك تذكير قبل ما يجي؟"),
    "weather.now": ("Want tomorrow's forecast too?", "بدك توقع بكرة كمان؟"),
    "fx.rate": ("Want another amount or currency?", "بدك تحول مبلغ تاني أو عملة تانية؟"),
    "number.words_ar": ("Want the digits in the other shape too?", "بدك الأرقام بالشكل التاني كمان؟"),
    # batch 20 coverage: every target below is verified a real tool or op.
    "weather.forecast": ("Want the whole 7-day outlook?", "بدك توقع الـ ٧ أيام كامل؟"),
    "prayer.times": ("Want the qibla direction too?", "بدك اتجاه القبلة كمان؟"),
    "sun.times": ("Want today's weather too?", "بدك طقس اليوم كمان؟"),
    "holiday.next": ("Want the full year's list?", "بدك قائمة عطل السنة كلها؟"),
    "hijri.today": ("Want the countdown to Eid?", "بدك العد التنازلي للعيد؟"),
    "time.until": ("Want a reminder when it arrives?", "بدك تذكير لما يوصل؟"),
    "pomodoro.plan": ("Want a reminder when each block ends?", "بدك تذكير بنهاية كل فترة؟"),
    "water.intake": ("Want a daily reminder?", "بدك تذكير يومي؟"),
    "ideal.weight": ("Want your protein goal too?", "بدك هدف البروتين كمان؟"),
    "onerm.calc": ("Want your heart-rate zones too?", "بدك مناطق نبض القلب كمان؟"),
    "time.world": ("Want the time in another city?", "بدك الوقت بمدينة تانية؟"),
    "unit.convert": ("Want another unit or value?", "بدك تحول وحدة أو قيمة تانية؟"),
    "crypto.price": ("Want it in another currency?", "بدك ياه بعملة تانية؟"),
    "news.headlines": ("Want me to search for more on one of them?", "بدك ابحثلك عن تفاصيل زيادة عن واحدة منهن؟"),
    "wiki.summary": ("Want the latest news on it too?", "بدك آخر الأخبار عنه كمان؟"),
    "epoch.convert": ("Want the other direction too?", "بدك التحويل بالاتجاه التاني؟"),
    "digit.convert": ("Want it in Arabic words too?", "بدك ياه تفقيط بالعربي كمان؟"),
    "tip.calc": ("Want it split per person?", "بدك تقسمها عالأشخاص؟"),
    # batch 24 items 4-14: the b21 everyday tools (wording approved by the owner).
    "watt.amps": ("Want the electricity cost of running it?", "بدك تحسب كلفة الكهربا لتشغيله؟"),
    "btu.ac": ("Want the electricity cost of running it?", "بدك تحسب كلفة الكهربا لتشغيله؟"),
    "battery.backup": ("Want to size solar panels to charge it?", "بدك تحدد ألواح شمسية لشحنها؟"),
    "solar.panels": ("Want battery backup for the night?", "بدك بطارية احتياطية لليل؟"),
    "dough.hydration": ("Want the baking temperature too?", "بدك حرارة الفرن للخبز كمان؟"),
    "yeast.convert": ("Want the dough hydration with it?", "بدك ترطيب العجينة معها؟"),
    "coffee.ratio": ("Want your safe daily caffeine limit?", "بدك حد الكافيين الآمن باليوم؟"),
    "oven.temp": ("Want a cooking measure converted too?", "بدك تحول مقياس طبخ كمان؟"),
    "rice.water": ("Want to scale the recipe up or down?", "بدك تكبر أو تصغر الوصفة؟"),
    "race.predict": ("Want the pace per km too?", "بدك وتيرة الكيلو كمان؟"),
    "age.planets": ("Want your exact age in days too?", "بدك عمرك بالأيام كمان؟"),
    "color.mix": ("Want the contrast ratio of the mix?", "بدك نسبة تباين الخليط؟"),
    "screen.ppi": ("Want the right viewing distance too?", "بدك مسافة المشاهدة الصح كمان؟"),
    "tv.distance": ("Want the pixel density at that size?", "بدك كثافة البكسل بهالحجم؟"),
    "fraction.simplify": ("Want it as a percentage too?", "بدك ياها نسبة مئوية كمان؟"),
    "amort.table": ("Want just the monthly payment figure?", "بدك بس رقم القسط الشهري؟"),
    "ring.size": ("Want shoe or shirt sizes too?", "بدك مقاسات أحذية أو قمصان كمان؟"),
    "grade.letter": ("Want the grade you need on the final?", "بدك العلامة اللي بدك ياها بالفاينل؟"),
    "text.caesar": ("Want ROT13 instead?", "بدك ROT13 بدالها؟"),
    # batch 24 items 15-21: older routed tools that had no mapping.
    "qibla.direction": ("Want today's prayer times too?", "بدك مواقيت الصلاة لليوم كمان؟"),
    "zodiac.sign": ("Want your Chinese zodiac too?", "بدك برجك الصيني كمان؟"),
    "chinese.zodiac": ("Want your Western zodiac too?", "بدك برجك الغربي كمان؟"),
    "moon.phase": ("Want sunrise and sunset too?", "بدك الشروق والغروب كمان؟"),
    "overtime.pay": ("Want that as a monthly rate?", "بدك ياها راتب شهري؟"),
    "unit.price": ("Want the discount math too?", "بدك حساب الخصم كمان؟"),
    "plate.loading": ("Want your one-rep max too?", "بدك الـ one-rep max تبعك كمان؟"),
    "protein.goal": ("Want your daily water target too?", "بدك هدف المي اليومي كمان؟"),
    "steps.convert": ("Want your pace from that too?", "بدك وتيرتك منها كمان؟"),
    "word.goal": ("Want the reading time for a text too?", "بدك وقت قراءة نص كمان؟"),
    # batch 28 items 1-25: the b25 everyday tools (wording pending parent review).
    "battery.charge": ("Want backup time for the night too?", "بدك وقت التشغيل الاحتياطي لليل كمان؟"),
    "blocks.wall": ("Want the concrete for the foundation too?", "بدك حساب البيتون للأساس كمان؟"),
    "bpm.delay": ("Want another note value at that tempo?", "بدك قيمة نوتة تانية ع نفس الإيقاع؟"),
    "concrete.mix": ("Want the block count for a wall too?", "بدك عدد البلوكات لحائط كمان؟"),
    "cron.next": ("Want a reminder when it next runs?", "بدك تذكير لما يحين موعده الجاي؟"),
    "date.quarter": ("Want the weekday of a date too?", "بدك تعرف يوم الأسبوع لتاريخ كمان؟"),
    "dial.code": ("Want the time there right now?", "بدك الوقت هناك هلق؟"),
    "generator.fuel": ("Want to add up your load in watts?", "بدك تجمع حملك بالواط؟"),
    "gold.karat": ("Want a currency converted too?", "بدك تحول عملة كمان؟"),
    "heater.watts": ("Want the cost of running it?", "بدك كلفة تشغيله؟"),
    "load.calc": ("Want the generator fuel for that load?", "بدك مازوت المولدة لهل حمل؟"),
    "meat.doneness": ("Want the oven temperature converted too?", "بدك تحول حرارة الفرن كمان؟"),
    "meeting.overlap": ("Want the time in another city too?", "بدك الوقت بمدينة تانية كمان؟"),
    "pan.convert": ("Want the baking temperature too?", "بدك حرارة الفرن كمان؟"),
    "pasta.water": ("Want the rice water ratio too?", "بدك مقياس مي الرز كمان؟"),
    "pet.food": ("Want it for the other pet too?", "بدك ياه لحيوان تاني كمان؟"),
    "pregnancy.week": ("Want a countdown to the due date?", "بدك عد تنازلي لموعد الولادة؟"),
    "print.size": ("Want the pixel density too?", "بدك كثافة البكسل كمان؟"),
    "probability.dice": ("Want different dice too?", "بدك تجرب نردات تانية؟"),
    "quit.savings": ("Want the savings in another currency?", "بدك التوفير بعملة تانية؟"),
    "quran.plan": ("Want a daily reminder for it?", "بدك تذكير يومي للورد؟"),
    "solar.payback": ("Want to size the panels first?", "بدك تحدد حجم الألواح كمان؟"),
    "sourdough.feed": ("Want the dough hydration too?", "بدك ترطيب العجينة كمان؟"),
    "tank.calc": ("Want the volume in other units?", "بدك الحجم بوحدات تانية؟"),
    "video.size": ("Want a print size from a photo too?", "بدك مقاس طباعة لصورة كمان؟"),
}

# Capability each offer points at (drift-pinned against the real registries).
SUGGEST_TARGET: dict[str, str] = {
    "task.create": "task.update",
    "eid.countdown": "task.create",
    "weather.now": "weather.forecast",
    "fx.rate": "fx.rate",
    "number.words_ar": "digit.convert",
    "weather.forecast": "weather.forecast",
    "prayer.times": "qibla.direction",
    "sun.times": "weather.now",
    "holiday.next": "holiday.list",
    "hijri.today": "eid.countdown",
    "time.until": "task.create",
    "pomodoro.plan": "task.create",
    "water.intake": "task.create",
    "ideal.weight": "protein.goal",
    "onerm.calc": "heart.zones",
    "time.world": "time.world",
    "unit.convert": "unit.convert",
    "crypto.price": "crypto.price",
    "news.headlines": "web.search",
    "wiki.summary": "news.headlines",
    "epoch.convert": "epoch.convert",
    "digit.convert": "number.words_ar",
    "tip.calc": "tip.calc",
    "watt.amps": "electricity.cost",
    "btu.ac": "electricity.cost",
    "battery.backup": "solar.panels",
    "solar.panels": "battery.backup",
    "dough.hydration": "oven.temp",
    "yeast.convert": "dough.hydration",
    "coffee.ratio": "caffeine.limit",
    "oven.temp": "cooking.convert",
    "rice.water": "recipe.scale",
    "race.predict": "pace.calc",
    "age.planets": "age.calc",
    "color.mix": "contrast.ratio",
    "screen.ppi": "tv.distance",
    "tv.distance": "screen.ppi",
    "fraction.simplify": "percent.calc",
    "amort.table": "loan.payment",
    "ring.size": "size.convert",
    "grade.letter": "grade.needed",
    "text.caesar": "text.rot13",
    "qibla.direction": "prayer.times",
    "zodiac.sign": "chinese.zodiac",
    "chinese.zodiac": "zodiac.sign",
    "moon.phase": "sun.times",
    "overtime.pay": "salary.convert",
    "unit.price": "discount.calc",
    "plate.loading": "onerm.calc",
    "protein.goal": "water.intake",
    "steps.convert": "pace.calc",
    "word.goal": "reading.time",
    "battery.charge": "battery.backup",
    "blocks.wall": "concrete.mix",
    "bpm.delay": "bpm.delay",
    "concrete.mix": "blocks.wall",
    "cron.next": "task.create",
    "date.quarter": "date.weekday",
    "dial.code": "time.world",
    "generator.fuel": "load.calc",
    "gold.karat": "fx.rate",
    "heater.watts": "electricity.cost",
    "load.calc": "generator.fuel",
    "meat.doneness": "oven.temp",
    "meeting.overlap": "time.world",
    "pan.convert": "oven.temp",
    "pasta.water": "rice.water",
    "pet.food": "pet.food",
    "pregnancy.week": "time.until",
    "print.size": "screen.ppi",
    "probability.dice": "probability.dice",
    "quit.savings": "fx.rate",
    "quran.plan": "task.create",
    "solar.payback": "solar.panels",
    "sourdough.feed": "dough.hydration",
    "tank.calc": "unit.convert",
    "video.size": "print.size",
}

OFFER_MAX = 120

# Failure-shaped first lines a quick-answer tool can return without raising. A suggestion
# never follows one of these.
_FAILURE_RE = re.compile(
    r"^(?:i couldn't|i have no|no wikipedia|i searched but|couldn't|unknown|use 3-letter|amount must|days must|"
    r"i'm searching too fast|use a 2-letter|year must|no more public holidays|that number is not valid|"
    # batch 24 item 1: the b21 tools' failure shapes (probed missing before their mappings landed).
    r"kind must be|unit must be|score must be|use a note like|use 6-digit hex|circumference out of|"
    r"months must be|percent must|text too long|give 1-40|no latin letters|"
    "ما قدرت|ما عندي|ما لقيت|استعمل رمز|المبلغ لازم|عدد الأيام|"
    "عم أبحث|الرقم غير|ما في عطل|السنة لازم|"
    # batch 24 item 2: the b22 AR failure lines (telegram localizes before for_answer runs).
    "نوع|وحدة الحرارة|لازم يكون|لازم تكون|استعمل اسم|استعمل ألوان|برّا مجال|النسبة لازم|النتيجة لازم|النوع لازم|المحيط برّا|عدد الأشهر|"
    # batch 28: the b25 tools' EN failure shapes (probed uncovered) and the b26
    # localized AR lines that slipped the older alternatives. The pattern is
    # ^-anchored, so alternatives carry their argument prefix.
    "\S+ must be a number|\S+ must be one of|\S+ must be between|\S+ must be within|"
    "\S+ must not be in the future|\S+ must be in the future|\S+ must list|"
    "country not in the table|cron field [^\n]* out of range|"
    "use 5 fields|bad cron|no run found|use 1-12 dice|"
    "عدّد الواطات|الدولة مو موجودة|استعمل 5 حقول|حقل كرون|تاريخ آخر دورة|تاريخ البداية|استعمل 1-12 نرد)",
    re.IGNORECASE,
)

# Answer content that already satisfies the offer, per tool (item: no redundant offers).
_SUPPRESS_IF: dict[str, tuple[str, ...]] = {
    "tip.calc": ("per person",),
    # batch 24 item 23: the amortization answer already prints the monthly payment -
    # offering 'just the payment figure' after it would be redundant.
    "amort.table": ("payment", "قسط"),
}


def suggestion_for(tool: str, ar: bool) -> str:
    """The follow-up offer for a tool, or ''. Pure lookup."""
    pair = SUGGEST_AFTER.get(tool)
    if not pair:
        return ""
    return pair[1] if ar else pair[0]


def last_offer_of(text: str) -> str:
    """The offer a bot message ended with, or '' - used to suppress an immediate repeat."""
    tail = (text or "").strip()
    if not tail:
        return ""
    for pair in SUGGEST_AFTER.values():
        for offer in pair:
            if tail.endswith(offer):
                return offer
    return ""


def for_answer(tool: str, out: str, ar: bool, last_offer: str = "") -> str:
    """The offer to append after a successful answer; '' after failures, unmapped tools,
    an answer that already satisfies the offer, or the same offer twice in a row."""
    if not out or _FAILURE_RE.search(out.strip()):
        return ""
    offer = suggestion_for(tool, ar)
    if not offer:
        return ""
    suppressed = _SUPPRESS_IF.get(tool, ())
    if any(marker in out for marker in suppressed):
        return ""
    if last_offer and offer == last_offer:
        return ""
    if len(out) + 1 + len(offer) > 700:  # REPLY_MAX: the offer is dropped whole, never severed
        return ""
    return offer
