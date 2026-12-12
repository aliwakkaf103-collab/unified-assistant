"""Program batch 13: 25 more exact local answer tools (items 289-313).
Same contract as answer_tools: pure, one short line, ValueError on bad input.
Health tools give plain-language context from published formulas (Devine, US Navy,
ACC/AHA blood-pressure classes, 220-age zones); they are not medical advice.
The hijri dates in eid_countdown/hijri_today are the tabular calendar, labeled
estimates: real hijri dates follow moon sighting."""
from __future__ import annotations

import math
import re
import secrets
from datetime import date, timedelta
from typing import Any, Callable

from app.answer_tools import _date, _fmt, _num
from app.answer_tools_b9 import _pos
from app.answer_tools_more import _greg_to_hijri, _hijri_to_greg


def unit_price(a: dict[str, Any]) -> str:
    p1, q1 = _pos(a.get("price1"), "price1"), _pos(a.get("qty1"), "qty1")
    p2, q2 = _pos(a.get("price2"), "price2"), _pos(a.get("qty2"), "qty2")
    u1, u2 = p1 / q1, p2 / q2
    winner = 1 if u1 < u2 else 2
    diff = abs(u1 - u2) / max(u1, u2) * 100
    return f"pack 1: {_fmt(round(u1, 4))}/unit, pack 2: {_fmt(round(u2, 4))}/unit - pack {winner} is cheaper by {_fmt(round(diff, 1))}%"


def rule_three(a: dict[str, Any]) -> str:
    x, y, c = _pos(a.get("a"), "a", True), _pos(a.get("b"), "b"), _pos(a.get("c"), "c", True)
    if x == 0:
        raise ValueError("a cannot be 0")
    return f"{_fmt(x)} : {_fmt(y)} = {_fmt(c)} : {_fmt(round(y * c / x, 6))}"


def budget_split(a: dict[str, Any]) -> str:
    inc = _pos(a.get("income"), "income", True)
    return (f"50/30/20 of {_fmt(inc)}: needs {_fmt(round(inc * 0.5, 2))}, "
            f"wants {_fmt(round(inc * 0.3, 2))}, savings {_fmt(round(inc * 0.2, 2))}")


_ONES_AR = ["", "واحد", "اثنان", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة", "عشرة",
            "أحد عشر", "اثنا عشر", "ثلاثة عشر", "أربعة عشر", "خمسة عشر", "ستة عشر", "سبعة عشر", "ثمانية عشر", "تسعة عشر"]
_TENS_AR = ["", "عشرة", "عشرون", "ثلاثون", "أربعون", "خمسون", "ستون", "سبعون", "ثمانون", "تسعون"]
_HUNDREDS_AR = ["", "مئة", "مئتان", "ثلاثمئة", "أربعمئة", "خمسمئة", "ستمئة", "سبعمئة", "ثمانمئة", "تسعمئة"]


def _under1000_ar(n: int) -> str:
    parts = []
    if n >= 100:
        parts.append(_HUNDREDS_AR[n // 100])
        n %= 100
    if 10 <= n < 20:
        parts.append(_ONES_AR[n])
    else:
        if n % 10:
            parts.append(_ONES_AR[n % 10])
        if n >= 10:
            parts.append(_TENS_AR[n // 10])
    return " و".join(parts)


def arabic_number_words(a: dict[str, Any]) -> str:
    n = int(_num(a.get("n"), "n"))
    if not 0 <= n <= 999_999_999:
        raise ValueError("n must be 0..999999999")
    if n == 0:
        return "0 = صفر"
    parts = []
    millions, rest = divmod(n, 1_000_000)
    thousands, ones = divmod(rest, 1_000)
    if millions:
        parts.append("مليون" if millions == 1 else "مليونان" if millions == 2 else _under1000_ar(millions) + " ملايين")
    if thousands:
        parts.append("ألف" if thousands == 1 else "ألفان" if thousands == 2 else _under1000_ar(thousands) + " آلاف")
    if ones:
        parts.append(_under1000_ar(ones))
    return f"{n} = " + " و".join(parts)


_DIG_W2A = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
_DIG_A2W = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def digit_convert(a: dict[str, Any]) -> str:
    text = str(a.get("text") or "")
    if not text.strip():
        raise ValueError("text is required")
    to = str(a.get("to") or "arabic").lower()
    if to in ("arabic", "ar", "eastern"):
        return text.translate(_DIG_W2A)
    if to in ("western", "en", "latin"):
        return text.translate(_DIG_A2W)
    raise ValueError("to must be arabic or western")


def steps_convert(a: dict[str, Any]) -> str:
    steps, km = a.get("steps"), a.get("km")
    if steps is None and km is None:
        raise ValueError("steps or km is required")
    stride_m = 0.75
    if steps is not None:
        s = _pos(steps, "steps", True)
        d = s * stride_m / 1000
        return f"{_fmt(s)} steps = {_fmt(round(d, 2))} km, about {_fmt(round(s * 0.04))} kcal"
    d = _pos(km, "km", True)
    return f"{_fmt(d)} km = {_fmt(round(d * 1000 / stride_m))} steps"


def water_intake(a: dict[str, Any]) -> str:
    w = _pos(a.get("weight_kg"), "weight_kg")
    liters = w * 35 / 1000
    return f"{_fmt(w)} kg -> about {_fmt(round(liters, 1))} L of water a day ({round(liters * 4)} glasses of 250ml)"


def ideal_weight(a: dict[str, Any]) -> str:
    h = _pos(a.get("height_cm"), "height_cm")
    sex = str(a.get("sex") or "male").lower()
    lo, hi = 18.5 * (h / 100) ** 2, 24.9 * (h / 100) ** 2
    inches_over_5ft = max(0.0, h / 2.54 - 60)
    devine = (50 if sex.startswith("m") else 45.5) + 2.3 * inches_over_5ft
    return f"height {_fmt(h)} cm: healthy range {_fmt(round(lo, 1))}-{_fmt(round(hi, 1))} kg (BMI 18.5-24.9), Devine estimate {_fmt(round(devine, 1))} kg"


def body_fat_navy(a: dict[str, Any]) -> str:
    sex = str(a.get("sex") or "male").lower()
    waist, neck, h = _pos(a.get("waist_cm"), "waist_cm"), _pos(a.get("neck_cm"), "neck_cm"), _pos(a.get("height_cm"), "height_cm")
    if sex.startswith("f"):
        hip = _pos(a.get("hip_cm"), "hip_cm")
        if waist + hip <= neck:
            raise ValueError("waist+hip must exceed neck")
        bf = 495 / (1.29579 - 0.35004 * math.log10(waist + hip - neck) + 0.22100 * math.log10(h)) - 450
    else:
        if waist <= neck:
            raise ValueError("waist must exceed neck")
        bf = 495 / (1.0324 - 0.19077 * math.log10(waist - neck) + 0.15456 * math.log10(h)) - 450
    return f"body fat (US Navy formula): {_fmt(round(bf, 1))}%"


def bp_category(a: dict[str, Any]) -> str:
    sys_, dia = int(_pos(a.get("systolic"), "systolic")), int(_pos(a.get("diastolic"), "diastolic"))
    if sys_ >= 180 or dia >= 120:
        cat = "hypertensive crisis - see a doctor now"
    elif sys_ >= 140 or dia >= 90:
        cat = "high blood pressure stage 2"
    elif sys_ >= 130 or dia >= 80:
        cat = "high blood pressure stage 1"
    elif sys_ >= 120 and dia < 80:
        cat = "elevated"
    else:
        cat = "normal"
    return f"{sys_}/{dia} is {cat} (ACC/AHA classes; a doctor interprets the full picture)"


def heart_zones(a: dict[str, Any]) -> str:
    age = int(_pos(a.get("age"), "age"))
    if not 5 <= age <= 120:
        raise ValueError("age must be 5..120")
    mx = 220 - age
    zones = [f"z{i} {lo}-{hi}%: {round(mx * lo / 100)}-{round(mx * hi / 100)}" for i, (lo, hi) in
             enumerate([(50, 60), (60, 70), (70, 80), (80, 90), (90, 100)], 1)]
    return f"max {_fmt(mx)} bpm; " + ", ".join(zones)


def day_of_year(a: dict[str, Any]) -> str:
    d = _date(a.get("date") or "today")
    n = d.timetuple().tm_yday
    total = 366 if d.year % 4 == 0 and (d.year % 100 != 0 or d.year % 400 == 0) else 365
    return f"{d} is day {n} of {d.year}; {total - n} day(s) left"


def _easter_gregorian(y: int) -> date:  # Anonymous Gregorian algorithm
    a_, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a_ + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m_ = (a_ + 11 * h + 22 * l_) // 451
    month, day = (h + l_ - 7 * m_ + 114) // 31, (h + l_ - 7 * m_ + 114) % 31 + 1
    return date(y, month, day)


def easter_date(a: dict[str, Any]) -> str:
    y = int(_num(a.get("year") or date.today().year, "year"))
    if not 1583 <= y <= 4099:
        raise ValueError("year must be 1583..4099")
    west = _easter_gregorian(y)
    # Orthodox Easter: computus on the Julian calendar, shifted to the Gregorian calendar
    a_, b, c = y % 4, y % 7, y % 19
    d_ = (19 * c + 15) % 30
    e_ = (2 * a_ + 4 * b - d_ + 34) % 7
    month, day = (d_ + e_ + 114) // 31, (d_ + e_ + 114) % 31 + 1
    shift = y // 100 - y // 400 - 2  # Julian->Gregorian day shift
    orth = date(y, month, day) + timedelta(days=shift)
    return f"{y}: Western Easter {west:%Y-%m-%d %A}, Orthodox Easter {orth:%Y-%m-%d %A}"


_HIJRI_MONTHS_AR = ["محرم", "صفر", "ربيع الأول", "ربيع الثاني", "جمادى الأولى", "جمادى الثانية",
                    "رجب", "شعبان", "رمضان", "شوال", "ذو القعدة", "ذو الحجة"]
_HIJRI_HOLIDAYS = [("Ramadan", "رمضان", 9, 1), ("Eid al-Fitr", "عيد الفطر", 10, 1), ("Day of Arafah", "يوم عرفة", 12, 9),
                   ("Eid al-Adha", "عيد الأضحى", 12, 10), ("Ashura", "عاشوراء", 1, 10), ("Mawlid", "المولد النبوي", 3, 12)]


def eid_countdown(a: dict[str, Any]) -> str:
    today = _date(a.get("on") or "today")
    hy, _, _ = _greg_to_hijri(today)
    want = str(a.get("event") or "").strip().lower()
    upcoming = []
    for name, name_ar, m, d in _HIJRI_HOLIDAYS:
        if want and want not in name.lower() and want not in name_ar:
            continue
        for y in (hy, hy + 1):
            g = _hijri_to_greg(y, m, d)
            if g >= today:
                upcoming.append((g, name, name_ar))
                break
    if not upcoming:
        raise ValueError(f"unknown event; known: {', '.join(n for n, _, _, _ in _HIJRI_HOLIDAYS)}")
    upcoming.sort()
    g, name, name_ar = upcoming[0]
    days = (g - today).days
    return f"{name} ({name_ar}): ~{g:%Y-%m-%d}, in {days} day(s) - tabular estimate, the real date follows moon sighting"


def hijri_today(a: dict[str, Any]) -> str:
    d = _date(a.get("date") or "today")
    hy, hm, hd = _greg_to_hijri(d)
    return f"{d} = {hd} {_HIJRI_MONTHS_AR[hm - 1]} {hy}هـ (tabular estimate)"


def period_next(a: dict[str, Any]) -> str:
    last = _date(a.get("last"), "last")
    cycle = int(_pos(a.get("cycle_days") or 28, "cycle_days"))
    if not 15 <= cycle <= 60:
        raise ValueError("cycle_days must be 15..60")
    today = date.today()
    nxt = last
    while nxt <= today:
        nxt += timedelta(days=cycle)
    dates = [nxt + timedelta(days=cycle * i) for i in range(3)]
    return f"cycle {cycle} days; next: " + ", ".join(f"{d:%Y-%m-%d}" for d in dates) + " (estimate)"


def attendance_calc(a: dict[str, Any]) -> str:
    attended, total = int(_pos(a.get("attended"), "attended", True)), int(_pos(a.get("total"), "total"))
    if attended > total:
        raise ValueError("attended cannot exceed total")
    target = _pos(a.get("target_percent") or 75, "target_percent")
    if not 0 < target <= 100:
        raise ValueError("target_percent must be 1..100")
    pct = attended / total * 100
    missable = math.floor((attended * 100 - target * total) / target)
    return (f"attendance {round(pct, 1)}% ({attended}/{total}); "
            + (f"you can miss {missable} more class(es) and stay at {target}%" if missable >= 0
               else f"you are below {target}%; attend the next {-missable} class(es) to recover"))


def pomodoro_plan(a: dict[str, Any]) -> str:
    mins = _pos(a.get("minutes"), "minutes")
    count = math.ceil(mins / 25)
    if count > 40:
        raise ValueError("minutes too large for one plan")
    parts = []
    rem = mins
    for i in range(1, count + 1):
        work = min(25.0, rem)
        rem -= work
        parts.append(f"work {int(work)}m")
        if i < count:
            parts.append(f"break {15 if i % 4 == 0 else 5}m")
    total_with_breaks = mins + (count - 1) * 5 + (count // 4) * 10
    return f"{_fmt(mins)} min of work = {count} pomodoro(s): " + " -> ".join(parts[:9]) + (f" ... ({_fmt(round(total_with_breaks))} min with breaks)" if count > 1 else "")


def word_goal(a: dict[str, Any]) -> str:
    total = _pos(a.get("total_words"), "total_words")
    if a.get("deadline"):
        days = (_date(a.get("deadline"), "deadline") - date.today()).days
        if days <= 0:
            raise ValueError("deadline must be in the future")
    else:
        days = int(_pos(a.get("days"), "days"))
    per = math.ceil(total / days)
    return f"{_fmt(total)} words in {days} day(s) = {_fmt(per)} words/day"


_TASHKEEL = re.compile(r"[\u064b-\u0652\u0653-\u0655\u0670\u0640]")


def arabic_strip_tashkeel(a: dict[str, Any]) -> str:
    text = str(a.get("text") or "")
    if not text.strip():
        raise ValueError("text is required")
    return _TASHKEEL.sub("", text)


def arabic_normalize(a: dict[str, Any]) -> str:
    text = str(a.get("text") or "")
    if not text.strip():
        raise ValueError("text is required")
    out = _TASHKEEL.sub("", text)
    return out.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي").replace("ة", "ه")


def password_gen(a: dict[str, Any]) -> str:
    n = int(_pos(a.get("length") or 16, "length"))
    if not 8 <= n <= 128:
        raise ValueError("length must be 8..128")
    lowers, uppers, digits, symbols = "abcdefghjkmnpqrstuvwxyz", "ABCDEFGHJKMNPQRSTUVWXYZ", "23456789", "!@#$%&*-_=+?"
    alphabet = lowers + uppers + digits + symbols
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(n))
        if all(any(c in cls for c in pw) for cls in (lowers, uppers, digits, symbols)):
            return pw


_COUNTRY_CODES = {"963": ("Syria", None), "961": ("Lebanon", None), "90": ("Turkey", None), "971": ("UAE", None),
                  "966": ("Saudi Arabia", None), "962": ("Jordan", None), "20": ("Egypt", None), "1": ("US/Canada", None), "44": ("UK", None), "49": ("Germany", None), "33": ("France", None)}
_SY_CARRIERS = {"93": "Syriatel", "98": "Syriatel", "99": "Syriatel", "94": "MTN Syria", "95": "MTN Syria", "96": "MTN Syria"}


def phone_info(a: dict[str, Any]) -> str:
    raw = re.sub(r"[\s\-()]", "", str(a.get("number") or ""))
    if not raw or not re.fullmatch(r"\+?\d{7,15}", raw):
        raise ValueError("number must be 7-15 digits, optional +")
    if raw.startswith("00"):
        raw = "+" + raw[2:]
    if not raw.startswith("+"):
        local = raw[1:] if raw.startswith("0") else raw
        carrier = _SY_CARRIERS.get(local[:2])
        if len(local) == 9 and carrier:
            return f"Syrian mobile ({carrier}): +963 {local}"
        raise ValueError("no country code; add + or the country prefix")
    for code in sorted(_COUNTRY_CODES, key=len, reverse=True):
        if raw[1:].startswith(code):
            country, _ = _COUNTRY_CODES[code]
            rest = raw[1 + len(code):]
            if code == "963":
                carrier = _SY_CARRIERS.get(rest[:2])
                if carrier:
                    return f"{country} mobile ({carrier}): +963 {rest}"
            return f"{country} number: +{code} {rest}"
    return f"international number, unknown country code: {raw[:4]}..."


def feels_like(a: dict[str, Any]) -> str:
    t = _num(a.get("temp_c"), "temp_c")
    wind = a.get("wind_kmh")
    hum = a.get("humidity_percent")
    if wind is not None and t <= 10:
        v = _pos(wind, "wind_kmh", True)
        f = 13.12 + 0.6215 * t - 11.37 * v ** 0.16 + 0.3965 * t * v ** 0.16
        return f"actual {_fmt(t)}C, feels like {_fmt(round(f, 1))}C with wind {_fmt(v)} km/h (wind chill)"
    if hum is not None and t >= 27:
        h = _pos(hum, "humidity_percent", True)
        tf = t * 9 / 5 + 32
        hi_f = (-42.379 + 2.04901523 * tf + 10.14333127 * h - 0.22475541 * tf * h - 0.00683783 * tf * tf
                - 0.05481717 * h * h + 0.00122874 * tf * tf * h + 0.00085282 * tf * h * h - 0.00000199 * tf * tf * h * h)
        return f"actual {_fmt(t)}C, feels like {_fmt(round((hi_f - 32) * 5 / 9, 1))}C at {h}% humidity (heat index)"
    return f"actual {_fmt(t)}C; no wind/humidity effect in range, feels about the same"


def paint_calc(a: dict[str, Any]) -> str:
    if a.get("area_m2") is not None:
        area = _pos(a.get("area_m2"), "area_m2")
    else:
        l_, w, h = _pos(a.get("length_m"), "length_m"), _pos(a.get("width_m"), "width_m"), _pos(a.get("height_m"), "height_m")
        area = 2 * (l_ + w) * h  # walls only, no ceiling
    coats = int(_pos(a.get("coats") or 2, "coats"))
    liters = area * coats / 10  # 10 m2 per liter per coat
    return f"walls {round(area, 1)} m2 x {coats} coat(s) = {_fmt(round(liters, 1))} L of paint (10 m2/L)"


TOOLS: dict[str, tuple[str, Callable[[dict[str, Any]], str]]] = {
    "unit.price": ('{"price1": n, "qty1": n, "price2": n, "qty2": n}  (which pack is cheaper per unit)', unit_price),
    "rule.three": ('{"a": n, "b": n, "c": n}  (a:b = c:?)', rule_three),
    "budget.split": ('{"income": n}  (50/30/20 needs/wants/savings)', budget_split),
    "number.words_ar": ('{"n": 0..999999999}  (Arabic words for a number - تفقيط)', arabic_number_words),
    "digit.convert": ('{"text": str, "to": arabic|western}  (digit shapes)', digit_convert),
    "steps.convert": ('{"steps": n} or {"km": n}  (steps <-> km and rough calories)', steps_convert),
    "water.intake": ('{"weight_kg": n}  (daily water in liters)', water_intake),
    "ideal.weight": ('{"height_cm": n, "sex": male|female}  (healthy range + Devine)', ideal_weight),
    "bodyfat.navy": ('{"sex": male|female, "waist_cm": n, "neck_cm": n, "height_cm": n, "hip_cm": n for women}  (US Navy body fat %)', body_fat_navy),
    "bp.category": ('{"systolic": n, "diastolic": n}  (ACC/AHA blood pressure class)', bp_category),
    "heart.zones": ('{"age": n}  (max bpm and 5 training zones)', heart_zones),
    "date.dayofyear": ('{"date": optional YYYY-MM-DD}  (nth day of year, days left)', day_of_year),
    "easter.date": ('{"year": optional}  (Western and Orthodox Easter)', easter_date),
    "eid.countdown": ('{"event": optional name, "on": optional date}  (next hijri holiday, tabular estimate)', eid_countdown),
    "hijri.today": ('{"date": optional}  (today in the hijri calendar, tabular estimate)', hijri_today),
    "period.next": ('{"last": YYYY-MM-DD, "cycle_days": optional 28}  (next 3 estimated dates)', period_next),
    "attendance.calc": ('{"attended": n, "total": n, "target_percent": optional 75}', attendance_calc),
    "pomodoro.plan": ('{"minutes": n}  (25/5 pomodoro blocks)', pomodoro_plan),
    "word.goal": ('{"total_words": n, "days": n} or {"total_words": n, "deadline": YYYY-MM-DD}', word_goal),
    "arabic.strip_tashkeel": ('{"text": str}  (remove harakat and tatweel)', arabic_strip_tashkeel),
    "arabic.normalize": ('{"text": str}  (alef/ya/ta-marbuta folding)', arabic_normalize),
    "password.gen": ('{"length": optional 16}  (secrets-based strong password)', password_gen),
    "phone.info": ('{"number": str}  (country and Syrian carrier from prefix)', phone_info),
    "feels.like": ('{"temp_c": n, "wind_kmh": optional, "humidity_percent": optional}  (wind chill / heat index)', feels_like),
    "paint.calc": ('{"area_m2": n} or {"length_m": n, "width_m": n, "height_m": n}, "coats": optional 2', paint_calc),
}
