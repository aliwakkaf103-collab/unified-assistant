"""Exact local answer tools: things a language model gets wrong or cannot know (arithmetic on dates, conversions, hashes).
Each tool is pure: it takes the args dict and returns one short line. No network, no database, no secrets."""
from __future__ import annotations

import hashlib
import json
import math
import random
import re
import statistics
import uuid
from datetime import date, datetime, timedelta
from typing import Any, Callable
from zoneinfo import ZoneInfo

DEFAULT_TZ = "Asia/Damascus"


def _num(v: Any, name: str = "value") -> float:
    try:
        x = float(str(v).replace(",", ""))
    except ValueError as exc:
        raise ValueError(f"{name} must be a number") from exc
    if math.isnan(x) or math.isinf(x):
        raise ValueError(f"{name} must be a number")
    return x


def _fmt(x: float) -> str:
    return str(int(x)) if x == int(x) and abs(x) < 1e15 else f"{x:.6g}"


def _date(v: Any, name: str = "date") -> date:
    from app import brain

    try:
        return brain.parse_date(v, DEFAULT_TZ)
    except ValueError as exc:
        raise ValueError(f"{name}: {exc}") from exc


def _tz(name: Any) -> ZoneInfo:
    try:
        return ZoneInfo(__import__("app.brain", fromlist=["x"]).resolve_tz(name, DEFAULT_TZ))
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"unknown time zone {str(name)[:40]}") from exc


_UNITS: dict[str, tuple[str, float]] = {
    "mm": ("len", 0.001), "cm": ("len", 0.01), "m": ("len", 1.0), "km": ("len", 1000.0), "in": ("len", 0.0254), "ft": ("len", 0.3048),
    "yd": ("len", 0.9144), "mi": ("len", 1609.344),
    "g": ("mass", 0.001), "kg": ("mass", 1.0), "lb": ("mass", 0.45359237), "oz": ("mass", 0.028349523125), "t": ("mass", 1000.0),
    "ml": ("vol", 0.001), "l": ("vol", 1.0), "gal": ("vol", 3.785411784), "cup": ("vol", 0.2365882365), "floz": ("vol", 0.0295735295625),
    "m/s": ("speed", 1.0), "km/h": ("speed", 1 / 3.6), "mph": ("speed", 0.44704), "kn": ("speed", 0.514444),
    "b": ("data", 1.0), "kb": ("data", 1e3), "mb": ("data", 1e6), "gb": ("data", 1e9), "tb": ("data", 1e12),
}


def unit_convert(a: dict[str, Any]) -> str:
    v = _num(a.get("value"))
    f, t = str(a.get("from") or "").strip().lower(), str(a.get("to") or "").strip().lower()
    temps = {"c", "f", "k"}
    if f in temps and t in temps:
        c = v if f == "c" else (v - 32) * 5 / 9 if f == "f" else v - 273.15
        r = c if t == "c" else c * 9 / 5 + 32 if t == "f" else c + 273.15
        return f"{_fmt(v)} {f.upper()} = {_fmt(round(r, 4))} {t.upper()}"
    if f not in _UNITS or t not in _UNITS:
        raise ValueError("unknown unit; known: " + ", ".join(sorted(_UNITS)) + ", c, f, k")
    if _UNITS[f][0] != _UNITS[t][0]:
        raise ValueError(f"cannot convert {f} to {t}")
    return f"{_fmt(v)} {f} = {_fmt(round(v * _UNITS[f][1] / _UNITS[t][1], 6))} {t}"


def tz_convert(a: dict[str, Any]) -> str:
    raw = str(a.get("time") or "").strip()
    try:
        dt = datetime.strptime(raw, "%Y-%m-%d %H:%M")
    except ValueError as exc:
        raise ValueError("time must be 'YYYY-MM-DD HH:MM'") from exc
    src, dst = _tz(a.get("from")), _tz(a.get("to"))
    out = dt.replace(tzinfo=src).astimezone(dst)
    return f"{raw} {src.key} = {out:%A %Y-%m-%d %H:%M} {dst.key}"


def date_add(a: dict[str, Any]) -> str:
    d = _date(a.get("date"))
    days = int(_num(a.get("days") or 0, "days")) + 7 * int(_num(a.get("weeks") or 0, "weeks"))
    months = int(_num(a.get("months") or 0, "months"))
    m = d.month - 1 + months
    y, mo = d.year + m // 12, m % 12 + 1
    last = (date(y + (mo == 12), mo % 12 + 1, 1) - timedelta(days=1)).day
    r = date(y, mo, min(d.day, last)) + timedelta(days=days)
    return f"{d} plus {months} months {days} days = {r} ({r:%A})"


def date_weekday(a: dict[str, Any]) -> str:
    d = _date(a.get("date"))
    return f"{d} is a {d:%A}"


def date_workdays(a: dict[str, Any]) -> str:
    s, e = _date(a.get("from")), _date(a.get("to"))
    if e < s:
        s, e = e, s
    if (e - s).days > 3660:
        raise ValueError("range too long (max 10 years)")
    weekend = {4, 5} if str(a.get("weekend") or "").lower() in ("fri-sat", "friday-saturday") else {5, 6}
    n = sum(1 for i in range((e - s).days + 1) if (s + timedelta(days=i)).weekday() not in weekend)
    return f"{n} working days from {s} to {e} inclusive (weekend {'Fri-Sat' if weekend == {4, 5} else 'Sat-Sun'})"


def text_count(a: dict[str, Any]) -> str:
    t = str(a.get("text") or "")
    return f"{len(t)} characters, {len(t.split())} words, {len(t.splitlines()) if t else 0} lines"


def list_sort(a: dict[str, Any]) -> str:
    items = a.get("items")
    if isinstance(items, str):
        items = [x.strip() for x in re.split(r"[,\n]", items) if x.strip()]
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    items = [str(x) for x in items[:200]]
    rev = str(a.get("order") or "asc").lower().startswith("d")
    try:
        out = sorted(items, key=lambda x: float(x.replace(",", "")), reverse=rev)
    except ValueError:
        out = sorted(items, key=str.lower, reverse=rev)
    return ", ".join(out)


def percent_calc(a: dict[str, Any]) -> str:
    kind = str(a.get("kind") or "of")
    x, y = _num(a.get("x"), "x"), _num(a.get("y"), "y")
    if kind == "of":
        return f"{_fmt(x)}% of {_fmt(y)} = {_fmt(round(x * y / 100, 6))}"
    if kind == "change":
        if x == 0:
            raise ValueError("cannot compute change from 0")
        return f"from {_fmt(x)} to {_fmt(y)} is {_fmt(round((y - x) / x * 100, 4))}%"
    if kind == "is":
        if y == 0:
            raise ValueError("y cannot be 0")
        return f"{_fmt(x)} is {_fmt(round(x / y * 100, 4))}% of {_fmt(y)}"
    raise ValueError("kind must be of, change or is")


def stats_summary(a: dict[str, Any]) -> str:
    vals = a.get("values")
    if isinstance(vals, str):
        vals = re.split(r"[,\s]+", vals.strip())
    if not isinstance(vals, list) or not vals:
        raise ValueError("values must be a non-empty list of numbers")
    xs = [_num(v) for v in vals[:1000]]
    sd = statistics.stdev(xs) if len(xs) > 1 else 0.0
    return (f"n {len(xs)}, sum {_fmt(round(sum(xs), 6))}, mean {_fmt(round(statistics.mean(xs), 6))}, median {_fmt(statistics.median(xs))}, "
            f"min {_fmt(min(xs))}, max {_fmt(max(xs))}, stdev {_fmt(round(sd, 6))}")


def base_convert(a: dict[str, Any]) -> str:
    fb, tb = int(_num(a.get("from_base") or 10, "from_base")), int(_num(a.get("to_base") or 10, "to_base"))
    if not (2 <= fb <= 36 and 2 <= tb <= 36):
        raise ValueError("bases must be 2 to 36")
    try:
        n = int(str(a.get("value")).strip(), fb)
    except ValueError as exc:
        raise ValueError(f"value is not valid in base {fb}") from exc
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    s, m = "", abs(n)
    while m:
        s = digits[m % tb] + s
        m //= tb
    return f"{a.get('value')} (base {fb}) = {('-' if n < 0 else '') + (s or '0')} (base {tb})"


def hash_digest(a: dict[str, Any]) -> str:
    algo = str(a.get("algo") or "sha256").lower()
    if algo not in ("sha256", "sha1", "md5", "sha512"):
        raise ValueError("algo must be sha256, sha1, md5 or sha512")
    return f"{algo}: {hashlib.new(algo, str(a.get('text') or '').encode()).hexdigest()}"


def uuid_new(_a: dict[str, Any]) -> str:
    return str(uuid.uuid4())


def random_number(a: dict[str, Any]) -> str:
    lo, hi = int(_num(a.get("min") if a.get("min") is not None else 1, "min")), int(_num(a.get("max") if a.get("max") is not None else 100, "max"))
    if lo > hi:
        raise ValueError("min must be at most max")
    return str(random.SystemRandom().randint(lo, hi))


def random_pick(a: dict[str, Any]) -> str:
    items = a.get("items")
    if isinstance(items, str):
        items = [x.strip() for x in re.split(r"[,\n]", items) if x.strip()]
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    return str(random.SystemRandom().choice(items))


def text_slug(a: dict[str, Any]) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(a.get("text") or "").lower()).strip("-")
    if not s:
        raise ValueError("nothing left to slug (Latin letters and digits only)")
    return s[:80]


def json_format(a: dict[str, Any]) -> str:
    raw = a.get("text")
    try:
        obj = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError as exc:
        return f"invalid JSON: {str(exc)[:100]}"
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True)[:1500]


def regex_test(a: dict[str, Any]) -> str:
    pat, text = str(a.get("pattern") or ""), str(a.get("text") or "")[:2000]
    if not pat or len(pat) > 100 or re.search(r"\)[+*{]", pat):
        raise ValueError("pattern must be 1-100 chars and without repeated groups")
    try:
        found = re.findall(pat, text)
    except re.error as exc:
        raise ValueError(f"bad pattern: {exc}") from exc
    return f"{len(found)} match(es)" + (": " + ", ".join(str(x) for x in found[:10]) if found else "")


def age_calc(a: dict[str, Any]) -> str:
    b, today = _date(a.get("birthdate"), "birthdate"), _date(a.get("on") or "today", "on")
    if b > today:
        raise ValueError("birthdate is in the future")
    years = today.year - b.year - ((today.month, today.day) < (b.month, b.day))
    return f"{years} years old on {today} ({(today - b).days} days)"


def loan_payment(a: dict[str, Any]) -> str:
    p, rate, n = _num(a.get("principal"), "principal"), _num(a.get("annual_rate_percent"), "annual_rate_percent"), int(_num(a.get("months"), "months"))
    if p <= 0 or n <= 0 or n > 1200 or rate < 0:
        raise ValueError("principal and months must be positive, rate not negative")
    r = rate / 1200
    pay = p / n if r == 0 else p * r / (1 - (1 + r) ** -n)
    return f"monthly payment {pay:.2f}, total {pay * n:.2f}, interest {pay * n - p:.2f}"


def split_bill(a: dict[str, Any]) -> str:
    total, people, tip = _num(a.get("total"), "total"), int(_num(a.get("people"), "people")), _num(a.get("tip_percent") or 0, "tip_percent")
    if people < 1 or total < 0 or tip < 0:
        raise ValueError("people must be at least 1, total and tip not negative")
    full = total * (1 + tip / 100)
    return f"total with tip {full:.2f}, each of {people} pays {full / people:.2f}"


def text_dedupe(a: dict[str, Any]) -> str:
    seen, out = set(), []
    for line in str(a.get("text") or "").splitlines():
        k = line.strip().lower()
        if k and k not in seen:
            seen.add(k)
            out.append(line.strip())
    return "\n".join(out)[:1500] or "nothing"


def time_until(a: dict[str, Any]) -> str:
    tz = _tz(a.get("tz"))
    raw = str(a.get("when") or "")
    try:
        t = datetime.strptime(raw, "%Y-%m-%d %H:%M" if " " in raw else "%Y-%m-%d").replace(tzinfo=tz)
    except ValueError as exc:
        raise ValueError("when must be 'YYYY-MM-DD HH:MM' or 'YYYY-MM-DD'") from exc
    secs = int((t - datetime.now(tz)).total_seconds())
    sign = "in" if secs >= 0 else "ago"
    s = abs(secs)
    return f"{sign}: {s // 86400} days {s % 86400 // 3600} hours {s % 3600 // 60} minutes" if sign == "in" else f"{s // 86400} days {s % 86400 // 3600} hours {s % 3600 // 60} minutes ago"


def calendar_month(a: dict[str, Any]) -> str:
    import calendar

    y, m = int(_num(a.get("year"), "year")), int(_num(a.get("month"), "month"))
    if not (1 <= m <= 12 and 1900 <= y <= 2200):
        raise ValueError("month 1-12, year 1900-2200")
    return calendar.TextCalendar(firstweekday=5 if str(a.get("week_starts") or "").lower().startswith("sat") else 0).formatmonth(y, m).rstrip()


_ROMAN = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]


def roman_convert(a: dict[str, Any]) -> str:
    v = str(a.get("value") or "").strip().upper()
    if v.isdigit():
        n = int(v)
        if not 1 <= n <= 3999:
            raise ValueError("number must be 1-3999")
        out = ""
        for val, sym in _ROMAN:
            while n >= val:
                out += sym
                n -= val
        return f"{v} = {out}"
    if re.fullmatch(r"M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})", v) and v:
        total, i = 0, 0
        for val, sym in _ROMAN:
            while v[i:i + len(sym)] == sym:
                total += val
                i += len(sym)
        return f"{v} = {total}"
    raise ValueError("give a number 1-3999 or a valid roman numeral")


def number_factors(a: dict[str, Any]) -> str:
    n = int(_num(a.get("n"), "n"))
    if not 2 <= n <= 10**12:
        raise ValueError("n must be 2 to 1e12")
    f, m, p = [], n, 2
    while p * p <= m:
        while m % p == 0:
            f.append(p)
            m //= p
        p += 1
    if m > 1:
        f.append(m)
    return f"{n} is prime" if len(f) == 1 else f"{n} = " + " x ".join(str(x) for x in f)


_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def date_next_weekday(a: dict[str, Any]) -> str:
    name = str(a.get("weekday") or "").strip().lower()
    cand = [i for i, w in enumerate(_WEEKDAYS) if w == name or w[:3] == name[:3] and len(name) >= 3]
    if not cand:
        raise ValueError("weekday must be monday to sunday")
    d = _date(a.get("from"), "from")
    ahead = (cand[0] - d.weekday()) % 7 or 7
    r = d + timedelta(days=ahead)
    return f"next {_WEEKDAYS[cand[0]]} after {d} is {r} (in {ahead} days)"


def time_world(a: dict[str, Any]) -> str:
    zones = a.get("zones")
    if isinstance(zones, str):
        zones = [z.strip() for z in zones.split(",") if z.strip()]
    if not isinstance(zones, list) or not zones:
        zones = [DEFAULT_TZ, "UTC", "Europe/London", "America/New_York", "Asia/Tokyo"]
    now = datetime.now(ZoneInfo("UTC"))
    return "\n".join(f"{_tz(z).key}: {now.astimezone(_tz(z)):%a %Y-%m-%d %H:%M}" for z in zones[:8])


TOOLS: dict[str, tuple[str, Callable[[dict[str, Any]], str]]] = {
    "unit.convert": ('{"value": num, "from": unit, "to": unit}  (length mm cm m km in ft yd mi, mass g kg lb oz t, volume ml l gal cup floz, speed m/s km/h mph kn, data b kb mb gb tb, temp c f k)', unit_convert),
    "tz.convert": ('{"time": "YYYY-MM-DD HH:MM", "from": IANA zone, "to": IANA zone}', tz_convert),
    "date.add": ('{"date": YYYY-MM-DD or today, "days": n, "weeks": n, "months": n}  (date after an offset, with weekday)', date_add),
    "date.weekday": ('{"date": YYYY-MM-DD or today}  (weekday name)', date_weekday),
    "date.workdays": ('{"from": date, "to": date, "weekend": optional "fri-sat"}  (working days between)', date_workdays),
    "text.count": ('{"text": str}  (characters, words, lines)', text_count),
    "list.sort": ('{"items": list or comma text, "order": asc|desc}  (numbers sorted numerically)', list_sort),
    "percent.calc": ('{"kind": of|change|is, "x": n, "y": n}  (x% of y | change x to y | x is what % of y)', percent_calc),
    "stats.summary": ('{"values": list or text of numbers}  (sum, mean, median, min, max, stdev)', stats_summary),
    "base.convert": ('{"value": str, "from_base": 2-36, "to_base": 2-36}', base_convert),
    "hash.digest": ('{"text": str, "algo": sha256|sha1|md5|sha512}', hash_digest),
    "uuid.new": ("{}  (a fresh random UUID)", uuid_new),
    "random.number": ('{"min": n, "max": n}  (fair random integer)', random_number),
    "random.pick": ('{"items": list or comma text}  (fair random choice)', random_pick),
    "text.slug": ('{"text": str}  (url slug)', text_slug),
    "json.format": ('{"text": json str}  (validate and pretty-print)', json_format),
    "regex.test": ('{"pattern": str, "text": str}  (matches)', regex_test),
    "age.calc": ('{"birthdate": YYYY-MM-DD, "on": optional date}  (exact age)', age_calc),
    "loan.payment": ('{"principal": n, "annual_rate_percent": n, "months": n}  (monthly payment)', loan_payment),
    "split.bill": ('{"total": n, "people": n, "tip_percent": n}', split_bill),
    "text.dedupe": ('{"text": multi-line str}  (remove repeated lines)', text_dedupe),
    "time.until": ('{"when": "YYYY-MM-DD HH:MM" or date, "tz": optional}  (countdown or time since)', time_until),
    "calendar.month": ('{"year": n, "month": 1-12, "week_starts": optional sat}  (month grid)', calendar_month),
    "date.next_weekday": ('{"weekday": monday..sunday, "from": date or today}  (date of the next such weekday)', date_next_weekday),
    "time.world": ('{"zones": optional list of IANA zones}  (current time in several cities)', time_world),
    "roman.convert": ('{"value": number 1-3999 or roman numeral}', roman_convert),
    "number.factors": ('{"n": int 2..1e12}  (prime check and factors)', number_factors),
}


def run(tool: str, args: dict[str, Any]) -> str:
    fn = TOOLS[tool][1]
    try:
        return fn(args)
    except ValueError as exc:
        return f"{tool}: {exc}"
    except Exception:  # noqa: BLE001
        return f"{tool}: could not compute that"


from app.answer_tools_more import TOOLS as _MORE  # noqa: E402

TOOLS.update(_MORE)
from app.answer_tools_b9 import TOOLS as _B9  # noqa: E402

TOOLS.update(_B9)
from app.answer_tools_b13 import TOOLS as _B13  # noqa: E402

TOOLS.update(_B13)
from app.answer_tools_b17 import TOOLS as _B17  # noqa: E402

TOOLS.update(_B17)
from app.answer_tools_b21 import TOOLS as _B21  # noqa: E402

TOOLS.update(_B21)
from app.answer_tools_b25 import TOOLS as _B25  # noqa: E402

TOOLS.update(_B25)
from app.live_tools import TOOLS as _LIVE  # noqa: E402

TOOLS.update(_LIVE)
