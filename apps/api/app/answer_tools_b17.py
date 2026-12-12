"""Program batch 17: 25 more exact local answer tools, round two (items 389-413).
Same contract as answer_tools/answer_tools_b13: pure, one short line, ValueError on bad input.
Health tools give plain-language context from published references (ISSN protein
bands, EFSA/FDA caffeine cap, Epley/Brzycki 1RM); they are not medical advice."""
from __future__ import annotations

import math
import re
import secrets
from datetime import date, datetime, timezone
from typing import Any, Callable

from app.answer_tools import _date, _fmt, _num
from app.answer_tools_b9 import _pos

_TASHKEEL = re.compile(r"[ً-ٰٟـ]")


def protein_goal(a: dict[str, Any]) -> str:
    w = _pos(a.get("weight_kg"), "weight_kg", True)
    act = str(a.get("activity") or "moderate").lower()
    bands = {"sedentary": (0.8, 1.0), "moderate": (1.2, 1.6), "athlete": (1.6, 2.2)}
    if act not in bands:
        raise ValueError("activity must be sedentary, moderate or athlete")
    lo, hi = bands[act]
    return (f"protein for {_fmt(w)} kg ({act}): {_fmt(round(w * lo))}-{_fmt(round(w * hi))} g/day "
            f"(target about {_fmt(round(w * (lo + hi) / 2))} g)")


def caffeine_limit(a: dict[str, Any]) -> str:
    cap = 400.0  # EFSA/FDA single-day cap for healthy adults
    w = a.get("weight_kg")
    base = f"safe daily caffeine for an adult: up to {_fmt(cap)} mg"
    if w is not None:
        base += f" (about {_fmt(round(cap / _pos(w, 'weight_kg', True), 1))} mg per kg of your weight)"
    return (f"{base} - roughly {_fmt(round(cap / 95))} cups of filter coffee, "
            f"{_fmt(round(cap / 63))} espressos or {_fmt(round(cap / 47))} cups of black tea")


def onerm_calc(a: dict[str, Any]) -> str:
    w = _pos(a.get("weight"), "weight", True)
    reps = int(_pos(a.get("reps"), "reps", True))
    if not 1 <= reps <= 15:
        raise ValueError("reps must be 1-15")
    epley = w * (1 + reps / 30)
    brzycki = w * 36 / (37 - reps)
    return (f"estimated one-rep max: {_fmt(round((epley + brzycki) / 2, 1))} kg "
            f"(Epley {_fmt(round(epley, 1))}, Brzycki {_fmt(round(brzycki, 1))})")


_PLATES = [25.0, 20.0, 15.0, 10.0, 5.0, 2.5, 1.25]


def plate_loading(a: dict[str, Any]) -> str:
    target = _pos(a.get("target"), "target", True)
    bar = _pos(a.get("bar") or 20, "bar", True)
    side = (target - bar) / 2
    if side < 0:
        raise ValueError("target is below the bar weight")
    remaining, used = side, []
    for p in _PLATES:
        while remaining >= p - 1e-9:
            used.append(p)
            remaining -= p
    loaded = bar + 2 * (side - remaining)
    if not used:
        raise ValueError("no plates needed")
    counts = {p: used.count(p) for p in _PLATES if used.count(p)}
    parts = " + ".join(f"{c}x{_fmt(p)}" for p, c in counts.items())
    out = f"per side: {parts} (bar {_fmt(bar)} kg, total {_fmt(loaded)} kg)"
    if remaining > 1e-9:
        out += f" - closest exact load to {_fmt(target)} kg"
    return out


_PAIR_RX = re.compile(r"(\d+(?:[.,]\d+)?) *: *(\d+(?:[.,]\d+)?)")


def cgpa_calc(a: dict[str, Any]) -> str:
    pairs = _PAIR_RX.findall(str(a.get("pairs") or ""))
    if not pairs:
        raise ValueError("no gpa:credits pairs")
    tot_p = tot_c = 0.0
    for g, c in pairs:
        g, c = _num(g), _num(c)
        if not 0 <= g <= 4 or c <= 0:
            raise ValueError("gpa must be 0-4 and credits positive")
        tot_p += g * c
        tot_c += c
    return f"cumulative GPA: {_fmt(round(tot_p / tot_c, 2))} over {_fmt(tot_c)} credits ({len(pairs)} semesters)"


_ZODIAC = [(120, "Capricorn", "الجدي"), (219, "Aquarius", "الدلو"), (321, "Pisces", "الحوت"),
           (420, "Aries", "الحمل"), (521, "Taurus", "الثور"), (621, "Gemini", "الجوزاء"),
           (723, "Cancer", "السرطان"), (823, "Leo", "الأسد"), (923, "Virgo", "العذراء"),
           (1023, "Libra", "الميزان"), (1122, "Scorpio", "العقرب"), (1222, "Sagittarius", "القوس"),
           (1232, "Capricorn", "الجدي")]
_ZRANGES = {"Aries": "Mar 21 - Apr 19", "Taurus": "Apr 20 - May 20", "Gemini": "May 21 - Jun 20",
            "Cancer": "Jun 21 - Jul 22", "Leo": "Jul 23 - Aug 22", "Virgo": "Aug 23 - Sep 22",
            "Libra": "Sep 23 - Oct 22", "Scorpio": "Oct 23 - Nov 21", "Sagittarius": "Nov 22 - Dec 21",
            "Capricorn": "Dec 22 - Jan 19", "Aquarius": "Jan 20 - Feb 18", "Pisces": "Feb 19 - Mar 20"}


def zodiac_sign(a: dict[str, Any]) -> str:
    d = _date(a.get("date") or f"2000-{int(_pos(a.get('month'), 'month', True)):02d}-{int(_pos(a.get('day'), 'day', True)):02d}")
    md = d.month * 100 + d.day
    for limit, en, ar in _ZODIAC:
        if md <= limit:
            return f"{d.strftime('%b %-d')} is {en} ({ar}), {_ZRANGES[en]}"
    raise ValueError("bad date")


_ANIMALS = [("Rat", "الجرذ"), ("Ox", "الثور"), ("Tiger", "النمر"), ("Rabbit", "الأرنب"),
            ("Dragon", "التنين"), ("Snake", "الثعبان"), ("Horse", "الحصان"), ("Goat", "الماعز"),
            ("Monkey", "القرد"), ("Rooster", "الديك"), ("Dog", "الكلب"), ("Pig", "الخنزير")]
_ELEMENTS = [("Wood", "الخشبي"), ("Fire", "الناري"), ("Earth", "الترابي"), ("Metal", "المعدني"), ("Water", "المائي")]


def chinese_zodiac(a: dict[str, Any]) -> str:
    y = int(_pos(a.get("year"), "year", True))
    if not 1900 <= y <= 2100:
        raise ValueError("year must be 1900-2100")
    en, ar = _ANIMALS[(y - 4) % 12]
    e_en, e_ar = _ELEMENTS[((y - 4) % 10) // 2]
    return f"{y} is the year of the {e_en} {en} ({ar} {e_ar})"


def leap_year(a: dict[str, Any]) -> str:
    y = int(_pos(a.get("year"), "year", True))
    leap = y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)
    nxt = y + 1
    while not (nxt % 4 == 0 and (nxt % 100 != 0 or nxt % 400 == 0)):
        nxt += 1
    days = 366 if leap else 365
    verb = "is a leap year" if leap else "is not a leap year"
    if leap:
        return f"{y} {verb} ({days} days)"
    return f"{y} {verb} ({days} days); next leap year is {nxt}"


def date_from_dayofyear(a: dict[str, Any]) -> str:
    y = int(_pos(a.get("year"), "year", True))
    n = int(_pos(a.get("day"), "day", True))
    if not 1 <= n <= 366:
        raise ValueError("day must be 1-366")
    from datetime import timedelta
    d = date(y, 1, 1) + timedelta(days=n - 1)
    if d.year != y:
        raise ValueError("bad day for that year")
    return f"day {n} of {y} is {d.isoformat()} ({d.strftime('%A')})"


def age_days(a: dict[str, Any]) -> str:
    born = _date(a.get("birthdate"))
    today = date(2026, 12, 9) if a.get("_today") else date.today()
    days = (today - born).days
    if days < 0:
        raise ValueError("birthdate is in the future")
    return f"born {born.isoformat()}: {_fmt(days)} days old (about {_fmt(days * 24)} hours, {_fmt(days * 24 * 60)} minutes)"


def tip_calc(a: dict[str, Any]) -> str:
    bill = _pos(a.get("bill"), "bill", True)
    pct = _pos(a.get("percent") or 15, "percent", True)
    people = int(_pos(a.get("people") or 1, "people", True))
    tip = bill * pct / 100
    total = bill + tip
    out = f"tip {_fmt(pct)}% of {_fmt(bill)} = {_fmt(round(tip, 2))}; total {_fmt(round(total, 2))}"
    if people > 1:
        out += f"; per person ({people}): {_fmt(round(total / people, 2))}"
    return out


_SYP_NOTES = [5000, 2000, 1000, 500, 200, 100, 50]


def currency_denominations(a: dict[str, Any]) -> str:
    amount = int(_pos(a.get("amount"), "amount", True))
    if amount <= 0:
        raise ValueError("amount must be positive")
    remaining, parts = amount, []
    for note in _SYP_NOTES:
        c, remaining = divmod(remaining, note)
        if c:
            parts.append(f"{c}x{_fmt(note)}")
    out = f"{_fmt(amount)} SYP = " + (" + ".join(parts) if parts else "nothing")
    if remaining:
        out += f" + {_fmt(remaining)} in coins"
    return out


def overtime_pay(a: dict[str, Any]) -> str:
    salary = _pos(a.get("salary"), "salary", True)
    hours = _pos(a.get("hours"), "hours", True)
    mult = _pos(a.get("multiplier") or 1.5, "multiplier", True)
    hourly = salary / (30 * 8)  # Syrian work-month basis: 30 days, 8h/day
    ot = hourly * hours * mult
    return (f"overtime {_fmt(hours)}h at {_fmt(mult)}x on {_fmt(salary)}/month: "
            f"hourly {_fmt(round(hourly, 2))}, overtime pay {_fmt(round(ot, 2))}")


def data_plan(a: dict[str, Any]) -> str:
    gb = _pos(a.get("gb"), "gb", True)
    days = _pos(a.get("days"), "days", True)
    per = gb / days
    out = f"{_fmt(gb)} GB over {_fmt(days)} days: {_fmt(round(per, 2))} GB/day"
    if per < 1:
        out = f"{_fmt(gb)} GB over {_fmt(days)} days: about {_fmt(round(per * 1024))} MB/day"
    return out


_ROT13 = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
                       "NOPQRSTUVWXYZABCDEFGHIJKLMnopqrstuvwxyzabcdefghijklm")


def text_rot13(a: dict[str, Any]) -> str:
    text = str(a.get("text") or "")
    if not text:
        raise ValueError("empty text")
    return f"rot13: {text.translate(_ROT13)}"


def text_reverse(a: dict[str, Any]) -> str:
    text = str(a.get("text") or "")
    if not text:
        raise ValueError("empty text")
    return f"reversed: {text[::-1]}"


_ALEF_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي"})


def text_palindrome(a: dict[str, Any]) -> str:
    text = str(a.get("text") or "")
    cleaned = _TASHKEEL.sub("", text).translate(_ALEF_FOLD).lower()
    cleaned = "".join(ch for ch in cleaned if ch.isalpha())
    if len(cleaned) < 2:
        raise ValueError("need at least two letters")
    verdict = "is a palindrome" if cleaned == cleaned[::-1] else "is not a palindrome"
    return f"\"{text}\" {verdict}"


def epoch_convert(a: dict[str, Any]) -> str:
    raw = str(a.get("value") or "").strip()
    if re.fullmatch(r"\d{6,12}", raw):
        dt = datetime.fromtimestamp(int(raw), tz=timezone.utc)
        return f"epoch {raw} = {dt.strftime('%Y-%m-%d %H:%M:%S')} UTC"
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})(?:[ T](\d{2}:\d{2})(?::\d{2})?)?", raw)
    if not m:
        raise ValueError("give an epoch number or a YYYY-MM-DD date")
    dt = datetime.fromisoformat(m.group(1) + "T" + (m.group(2) or "00:00") + ":00+00:00")
    return f"{raw} UTC = epoch {int(dt.timestamp())}"


_DOW = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_MONTHS = ["January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December"]


def _cron_field(field: str, lo: int, hi: int) -> str:
    if field == "*":
        return "every"
    if field.startswith("*/"):
        return f"every {field[2:]}"
    if re.fullmatch(r"\d+", field):
        if not lo <= int(field) <= hi:
            raise ValueError("cron field out of range")
        return field
    if re.fullmatch(r"\d+-\d+", field):
        a_, b_ = field.split("-")
        if not lo <= int(a_) <= int(b_) <= hi:
            raise ValueError("cron field out of range")
        return field
    if re.fullmatch(r"\d+(?:,\d+)+", field):
        vals = [int(x) for x in field.split(",")]
        if any(not lo <= v <= hi for v in vals):
            raise ValueError("cron field out of range")
        return field
    raise ValueError("unsupported cron field")


def cron_explain(a: dict[str, Any]) -> str:
    fields = str(a.get("expr") or "").split()
    if len(fields) != 5:
        raise ValueError("cron needs 5 fields")
    minute, hour, dom, month, dow = fields
    mi, ho = _cron_field(minute, 0, 59), _cron_field(hour, 0, 23)
    dm, mo, dw = _cron_field(dom, 1, 31), _cron_field(month, 1, 12), _cron_field(dow, 0, 7)
    if mi == "every" and ho == "every":
        when = "every minute"
    elif mi.startswith("every ") and ho == "every":
        when = f"{mi} minutes"
    elif mi.isdigit() and ho.isdigit():
        when = f"at {int(ho):02d}:{int(mi):02d}"
    elif mi.isdigit() and ho == "every":
        when = f"at minute {mi} of every hour"
    else:
        when = f"minutes [{minute}], hours [{hour}]"
    parts = [when]
    if dm != "every":
        parts.append(f"on day-of-month {dm}" if dm.isdigit() else f"on days-of-month {dm}")
    if mo != "every":
        names = ", ".join(_MONTHS[int(x) - 1] for x in mo.split(",")) if "," in mo else (_MONTHS[int(mo) - 1] if mo.isdigit() else mo)
        parts.append(f"in {names}")
    if dw != "every":
        def _dname(v: str) -> str:
            return _DOW[(int(v) - 1) % 7]
        names = ", ".join(_dname(x) for x in dw.split(",")) if "," in dw else (_dname(dw) if dw.isdigit() else dw)
        parts.append(f"on {names}")
    return f"cron \"{' '.join(fields)}\": " + ", ".join(parts)


def url_parse(a: dict[str, Any]) -> str:
    from urllib.parse import urlsplit
    raw = str(a.get("url") or "").strip()
    if not raw:
        raise ValueError("empty url")
    if "://" not in raw:
        raw = "https://" + raw
    p = urlsplit(raw)
    if not p.hostname or " " in p.hostname:
        raise ValueError("not a url")
    out = f"scheme {p.scheme}, host {p.hostname}"
    if p.port:
        out += f", port {p.port}"
    if p.path and p.path != "/":
        out += f", path {p.path}"
    if p.query:
        out += f", query {p.query}"
    if p.fragment:
        out += f", fragment {p.fragment}"
    return out


def tiles_calc(a: dict[str, Any]) -> str:
    L = _pos(a.get("length_m"), "length_m", True)
    W = _pos(a.get("width_m"), "width_m", True)
    tile = _pos(a.get("tile_cm") or 60, "tile_cm", True)
    waste = _pos(a.get("waste_percent") or 10, "waste_percent", True)
    area = L * W
    t_area = (tile / 100) ** 2
    need = math.ceil(area / t_area)
    total = math.ceil(need * (1 + waste / 100))
    return (f"{_fmt(L)}x{_fmt(W)} m = {_fmt(round(area, 2))} m2; {_fmt(tile)}x{_fmt(tile)} cm tiles "
            f"({_fmt(round(t_area, 4))} m2 each): {need} tiles, with {_fmt(waste)}% waste buy {total}")


_FRAC = {"½": 0.5, "¼": 0.25, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3}
_QTY_RX = re.compile(r"^\s*(\d+(?:[.,]\d+)?(?:\s*/\s*\d+)?|[½¼¾⅓⅔])")


def _parse_qty(s: str) -> float:
    s = s.strip()
    if s in _FRAC:
        return _FRAC[s]
    if "/" in s:
        a_, b_ = s.split("/")
        return _num(a_) / _num(b_)
    return _num(s)


def _fmt_qty(x: float) -> str:
    if x == int(x):
        return _fmt(int(x))
    for ch, v in _FRAC.items():
        if abs(x - v) < 1e-9:
            return ch
    whole = int(x)
    for ch, v in _FRAC.items():
        if abs(x - whole - v) < 1e-9 and whole:
            return f"{whole}{ch}"
    return _fmt(round(x, 2))


def recipe_scale(a: dict[str, Any]) -> str:
    text = str(a.get("text") or "")
    factor = _pos(a.get("factor"), "factor", True)
    if not text:
        raise ValueError("no ingredients")
    out_lines = []
    for seg in re.split(r"[,;\n]", text):
        seg = seg.strip()
        if not seg:
            continue
        m = _QTY_RX.match(seg)
        if m:
            qty = _parse_qty(m.group(1)) * factor
            out_lines.append(_fmt_qty(qty) + seg[m.end():])
        else:
            out_lines.append(seg)
    return f"scaled x{_fmt(factor)}: " + ", ".join(out_lines)


def size_convert(a: dict[str, Any]) -> str:
    size = str(a.get("size") or "").strip().upper()
    kind = str(a.get("kind") or "shoe").lower()
    sex = str(a.get("sex") or "men").lower()
    if kind == "shirt":
        table = {"44": "XS", "46": "S", "48": "M", "50": "L", "52": "XL", "54": "XXL", "56": "3XL"}
        rev = {v: k for k, v in table.items()}
        if size in table:
            return f"EU {size} shirt = {table[size]}"
        if size in rev:
            return f"{size} shirt = EU {rev[size]}"
        raise ValueError("unknown shirt size")
    if kind != "shoe":
        raise ValueError("kind must be shoe or shirt")
    eu = int(_pos(size, "size", True))
    if not 35 <= eu <= 50:
        raise ValueError("EU shoe size must be 35-50")
    if sex == "men":
        us, uk = eu - 33, eu - 34
    else:
        us, uk = eu - 31, eu - 33
    return f"EU {eu} ({sex}'s shoe) = US {us}, UK {uk}"


_DICE_RX = re.compile(r"^(\d{1,2})d(\d{1,3})$", re.I)


def dice_roll(a: dict[str, Any]) -> str:
    m = _DICE_RX.match(str(a.get("expr") or "").strip())
    if not m:
        raise ValueError("use NdM like 2d6")
    n, sides = int(m.group(1)), int(m.group(2))
    if not 1 <= n <= 20 or not 2 <= sides <= 100:
        raise ValueError("1-20 dice, 2-100 sides")
    rolls = [secrets.randbelow(sides) + 1 for _ in range(n)]
    return f"{n}d{sides}: " + " + ".join(str(r) for r in rolls) + f" = {sum(rolls)}"


def _lum(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        raise ValueError("hex color like #rrggbb")
    def chan(i: int) -> float:
        c = int(h[i:i + 2], 16) / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * chan(0) + 0.7152 * chan(2) + 0.0722 * chan(4)


def contrast_ratio(a: dict[str, Any]) -> str:
    l1, l2 = _lum(str(a.get("color1") or "")), _lum(str(a.get("color2") or ""))
    hi, lo = max(l1, l2), min(l1, l2)
    ratio = (hi + 0.05) / (lo + 0.05)
    grade = "passes AAA" if ratio >= 7 else ("passes AA" if ratio >= 4.5 else "fails AA")
    return f"contrast {a.get('color1')} vs {a.get('color2')}: {round(ratio, 2)}:1 - {grade} for normal text"


TOOLS: dict[str, tuple[str, Callable[[dict[str, Any]], str]]] = {
    "protein.goal": ('{"weight_kg": n, "activity": optional sedentary|moderate|athlete}  (daily protein grams)', protein_goal),
    "caffeine.limit": ('{"weight_kg": optional n}  (safe daily caffeine, EFSA/FDA cap)', caffeine_limit),
    "onerm.calc": ('{"weight": n, "reps": 1..15}  (one-rep max, Epley + Brzycki)', onerm_calc),
    "plate.loading": ('{"target": n, "bar": optional 20}  (barbell plates per side)', plate_loading),
    "cgpa.calc": ('{"pairs": "gpa:credits gpa:credits ..."}  (cumulative GPA)', cgpa_calc),
    "zodiac.sign": ('{"date": YYYY-MM-DD} or {"month": n, "day": n}  (western zodiac)', zodiac_sign),
    "chinese.zodiac": ('{"year": 1900..2100}  (animal + element)', chinese_zodiac),
    "leap.year": ('{"year": n}  (leap or not + next leap)', leap_year),
    "date.from_dayofyear": ('{"year": n, "day": 1..366}  (inverse of date.dayofyear)', date_from_dayofyear),
    "age.days": ('{"birthdate": YYYY-MM-DD}  (age in days/hours)', age_days),
    "tip.calc": ('{"bill": n, "percent": optional 15, "people": optional 1}', tip_calc),
    "currency.denominations": ('{"amount": n}  (SYP note breakdown)', currency_denominations),
    "overtime.pay": ('{"salary": n, "hours": n, "multiplier": optional 1.5}  (Syrian work-month basis)', overtime_pay),
    "data.plan": ('{"gb": n, "days": n}  (per-day data budget)', data_plan),
    "text.rot13": ('{"text": str}', text_rot13),
    "text.reverse": ('{"text": str}', text_reverse),
    "text.palindrome": ('{"text": str}  (strips tashkeel/spaces/case)', text_palindrome),
    "epoch.convert": ('{"value": epoch | YYYY-MM-DD[ HH:MM]}  (UTC both ways)', epoch_convert),
    "cron.explain": ('{"expr": 5-field cron}  (human schedule)', cron_explain),
    "url.parse": ('{"url": str}  (scheme/host/port/path/query)', url_parse),
    "tiles.calc": ('{"length_m": n, "width_m": n, "tile_cm": optional 60, "waste_percent": optional 10}', tiles_calc),
    "recipe.scale": ('{"text": ingredients, "factor": n}  (scales quantities, keeps fractions)', recipe_scale),
    "size.convert": ('{"size": str, "kind": optional shoe|shirt, "sex": optional men|women}  (EU/US/UK)', size_convert),
    "dice.roll": ('{"expr": NdM}  (1-20 dice, 2-100 sides)', dice_roll),
    "contrast.ratio": ('{"color1": "#rrggbb", "color2": "#rrggbb"}  (WCAG ratio)', contrast_ratio),
}
