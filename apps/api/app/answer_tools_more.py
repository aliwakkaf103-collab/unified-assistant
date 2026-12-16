"""Batch 9 answer tools: more exact local answers. Pure functions, no network, no database, no secrets.
Each takes the args dict and returns one short line; ValueError messages are shown to the owner as is."""
from __future__ import annotations

import base64
import binascii
import colorsys
import ipaddress
import math
import re
from datetime import date, datetime, timedelta
from typing import Any, Callable

from app.answer_tools import _date, _fmt, _num


def _int(v: Any, name: str, lo: int, hi: int) -> int:
    x = _num(v, name)
    if x != int(x) or not lo <= x <= hi:
        raise ValueError(f"{name} must be a whole number from {lo} to {hi}")
    return int(x)


def _items(v: Any) -> list[str]:
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()][:500]
    return [p.strip() for p in re.split(r"[,\n;،]", str(v or "")) if p.strip()][:500]


# ---- Hijri (tabular Islamic calendar, civil epoch: approximate, can differ by a day from moon sighting) ----
_HIJRI_MONTHS = ["Muharram", "Safar", "Rabi al-awwal", "Rabi al-thani", "Jumada al-awwal", "Jumada al-thani", "Rajab", "Shaban",
                 "Ramadan", "Shawwal", "Dhu al-Qadah", "Dhu al-Hijjah"]


def _greg_to_hijri(d: date) -> tuple[int, int, int]:
    jd = d.toordinal() + 1721425
    days = jd - 1948440 + 10632
    n = (days - 1) // 10631
    days = days - 10631 * n + 354
    j = ((10985 - days) // 5316) * ((50 * days) // 17719) + (days // 5670) * ((43 * days) // 15238)
    days = days - ((30 - j) // 15) * ((17719 * j) // 50) - (j // 16) * ((15238 * j) // 43) + 29
    m = (24 * days) // 709
    day = days - (709 * m) // 24
    year = 30 * n + j - 30
    return year, m, day


def _hijri_to_greg(y: int, m: int, d: int) -> date:
    jd = (11 * y + 3) // 30 + 354 * y + 30 * m - (m - 1) // 2 + d + 1948440 - 385
    return date.fromordinal(jd - 1721425)


def hijri_convert(a: dict[str, Any]) -> str:
    if a.get("hijri"):
        m = re.fullmatch(r"(\d{3,4})[-/](\d{1,2})[-/](\d{1,2})", str(a["hijri"]).strip())
        if not m:
            raise ValueError("hijri must look like 1448-09-01")
        y, mo, d = (int(x) for x in m.groups())
        if not (1 <= mo <= 12 and 1 <= d <= 30):
            raise ValueError("that Hijri date does not exist")
        return f"{y}-{mo:02d}-{d:02d} AH = {_hijri_to_greg(y, mo, d).isoformat()} (approximate)"
    g = _date(a.get("date"))
    y, mo, d = _greg_to_hijri(g)
    return f"{g.isoformat()} = {d} {_HIJRI_MONTHS[mo - 1]} {y} AH (approximate, +-1 day)"


# ---- times and durations ----
def _hm(v: Any, name: str) -> int:
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(v or "").strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise ValueError(f"{name} must be HH:MM (24 hour)")
    return int(m.group(1)) * 60 + int(m.group(2))


def _dur_minutes(v: Any) -> float:
    s = str(v or "").strip().lower()
    if re.fullmatch(r"-?\d+(\.\d+)?", s):
        return float(s)
    tot, found = 0.0, False
    for num, unit in re.findall(r"(\d+(?:\.\d+)?)\s*(d|h|m|s)", s):
        found = True
        tot += float(num) * {"d": 1440, "h": 60, "m": 1, "s": 1 / 60}[unit]
    if not found:
        raise ValueError("duration like 2h45m, 90 (minutes) or 1d2h")
    return tot


def time_add(a: dict[str, Any]) -> str:
    start = _hm(a.get("time"), "time")
    delta = _dur_minutes(a.get("duration"))
    total = start + round(delta)
    days, rem = divmod(total, 1440)
    note = "" if days == 0 else f" ({'+' if days > 0 else ''}{days} day)" if abs(days) == 1 else f" ({'+' if days > 0 else ''}{days} days)"
    return f"{a.get('time')} + {a.get('duration')} = {rem // 60:02d}:{rem % 60:02d}{note}"


def time_diff(a: dict[str, Any]) -> str:
    s, e = _hm(a.get("from"), "from"), _hm(a.get("to"), "to")
    d = (e - s) % 1440
    return f"{a.get('from')} to {a.get('to')} = {d // 60}h {d % 60}m (to is taken as the next occurrence)"


def duration_format(a: dict[str, Any]) -> str:
    secs = _num(a.get("seconds"), "seconds")
    if secs < 0 or secs > 1e10:
        raise ValueError("seconds must be 0 to 10 billion")
    s = int(round(secs))
    d, r = divmod(s, 86400)
    h, r = divmod(r, 3600)
    m, sec = divmod(r, 60)
    parts = [f"{n}{u}" for n, u in ((d, "d"), (h, "h"), (m, "m"), (sec, "s")) if n]
    return f"{s} seconds = {' '.join(parts) or '0s'}"


# ---- data size ----
_BYTES = {"b": 1, "kb": 1000, "mb": 1000**2, "gb": 1000**3, "tb": 1000**4, "kib": 1024, "mib": 1024**2, "gib": 1024**3, "tib": 1024**4}


def bytes_convert(a: dict[str, Any]) -> str:
    v = _num(a.get("value"))
    f, t = str(a.get("from") or "").strip().lower(), str(a.get("to") or "").strip().lower()
    if f not in _BYTES or t not in _BYTES:
        raise ValueError("units: " + ", ".join(_BYTES))
    return f"{_fmt(v)} {f} = {_fmt(round(v * _BYTES[f] / _BYTES[t], 6))} {t}"


# ---- money ----
def compound_interest(a: dict[str, Any]) -> str:
    p, r, y = _num(a.get("principal"), "principal"), _num(a.get("annual_rate_percent"), "annual_rate_percent"), _num(a.get("years"), "years")
    n = _int(a.get("per_year", 12), "per_year", 1, 365)
    if p < 0 or y < 0 or y > 200 or r < -100 or r > 1000:
        raise ValueError("principal, years (max 200) or rate out of range")
    total = p * (1 + r / 100 / n) ** (n * y)
    return f"{_fmt(p)} at {_fmt(r)}% for {_fmt(y)} years, compounded {n}x a year = {total:,.2f} (interest {total - p:,.2f})"


def discount_calc(a: dict[str, Any]) -> str:
    price, disc = _num(a.get("price"), "price"), _num(a.get("discount_percent", 0), "discount_percent")
    tax = _num(a.get("tax_percent", 0), "tax_percent")
    if price < 0 or not 0 <= disc <= 100 or tax < 0:
        raise ValueError("price, discount (0-100) or tax out of range")
    after = price * (1 - disc / 100)
    final = after * (1 + tax / 100)
    return f"{price:,.2f} - {_fmt(disc)}% = {after:,.2f}; with {_fmt(tax)}% tax = {final:,.2f} (you save {price - after:,.2f})"


def margin_calc(a: dict[str, Any]) -> str:
    cost, price = _num(a.get("cost"), "cost"), _num(a.get("price"), "price")
    if cost < 0 or price <= 0:
        raise ValueError("cost must be 0 or more and price above 0")
    profit = price - cost
    markup = "n/a" if cost == 0 else f"{profit / cost * 100:.2f}%"
    return f"profit {profit:,.2f}; margin {profit / price * 100:.2f}% of price; markup {markup} of cost"


# ---- everyday maths ----
def speed_calc(a: dict[str, Any]) -> str:
    d, t, s = a.get("distance"), a.get("hours"), a.get("speed")
    given = [x for x in (d, t, s) if x not in (None, "")]
    if len(given) != 2:
        raise ValueError("give exactly two of distance, hours, speed")
    if s in (None, ""):
        dd, tt = _num(d, "distance"), _num(t, "hours")
        if tt <= 0:
            raise ValueError("hours must be above 0")
        return f"speed = {_fmt(round(dd / tt, 4))}"
    if t in (None, ""):
        dd, ss = _num(d, "distance"), _num(s, "speed")
        if ss <= 0:
            raise ValueError("speed must be above 0")
        h = dd / ss
        return f"time = {_fmt(round(h, 4))} hours ({int(h)}h {round((h - int(h)) * 60)}m)"
    return f"distance = {_fmt(round(_num(t, 'hours') * _num(s, 'speed'), 4))}"


def bmi_calc(a: dict[str, Any]) -> str:
    kg, cm = _num(a.get("kg"), "kg"), _num(a.get("cm"), "cm")
    if not 2 <= kg <= 500 or not 30 <= cm <= 272:
        raise ValueError("kg 2-500 and cm 30-272")
    b = kg / (cm / 100) ** 2
    band = "underweight" if b < 18.5 else "normal" if b < 25 else "overweight" if b < 30 else "obese"
    return f"BMI {b:.1f} ({band} by the WHO adult bands; not medical advice)"


def gcd_lcm(a: dict[str, Any]) -> str:
    nums = [int(_num(x, "value")) for x in _items(a.get("values"))]
    if len(nums) < 2 or len(nums) > 20 or any(abs(n) > 10**15 for n in nums):
        raise ValueError("give 2 to 20 whole numbers")
    g = 0
    lcm = 1
    for n in nums:
        g = math.gcd(g, n)
        lcm = math.lcm(lcm, n)
    return f"gcd = {g}, lcm = {lcm}"


def prime_next(a: dict[str, Any]) -> str:
    n = _int(a.get("n"), "n", 0, 10**12)
    x = n + 1
    while True:
        if x >= 2 and all(x % p for p in range(2, int(math.isqrt(x)) + 1)):
            return f"next prime after {n} is {x}"
        x += 1


def fib_nth(a: dict[str, Any]) -> str:
    n = _int(a.get("n"), "n", 0, 5000)
    x, y = 0, 1
    for _ in range(n):
        x, y = y, x + y
    s = str(x)
    return f"F({n}) = {s if len(s) <= 60 else s[:20] + '...' + s[-10:] + f' ({len(s)} digits)'}"


def combinatorics_calc(a: dict[str, Any]) -> str:
    kind = str(a.get("kind") or "").lower()
    n = _int(a.get("n"), "n", 0, 1000)
    if kind == "factorial":
        f = math.factorial(min(n, 170)) if n <= 170 else None
        if f is None:
            raise ValueError("n up to 170 for factorial")
        s = str(f)
        return f"{n}! = {s if len(s) <= 40 else s[:15] + '... (' + str(len(s)) + ' digits)'}"
    k = _int(a.get("k"), "k", 0, 1000)
    if k > n:
        raise ValueError("k cannot be larger than n")
    if kind in ("ncr", "combinations"):
        return f"C({n},{k}) = {math.comb(n, k)}"
    if kind in ("npr", "permutations"):
        return f"P({n},{k}) = {math.perm(n, k)}"
    raise ValueError("kind: factorial, ncr or npr")


def quadratic_solve(a: dict[str, Any]) -> str:
    qa, qb, qc = _num(a.get("a"), "a"), _num(a.get("b"), "b"), _num(a.get("c"), "c")
    if qa == 0:
        if qb == 0:
            raise ValueError("not an equation: a and b are both 0")
        return f"linear: x = {_fmt(round(-qc / qb, 8))}"
    disc = qb * qb - 4 * qa * qc
    if disc > 0:
        r1, r2 = (-qb + math.sqrt(disc)) / (2 * qa), (-qb - math.sqrt(disc)) / (2 * qa)
        return f"two real roots: x = {_fmt(round(r1, 8))} and x = {_fmt(round(r2, 8))} (discriminant {_fmt(disc)})"
    if disc == 0:
        return f"one double root: x = {_fmt(round(-qb / (2 * qa), 8))}"
    re_, im = -qb / (2 * qa), math.sqrt(-disc) / (2 * qa)
    return f"complex roots: {_fmt(round(re_, 6))} +- {_fmt(round(abs(im), 6))}i"


def geometry_calc(a: dict[str, Any]) -> str:
    shape = str(a.get("shape") or "").lower()
    x = _num(a.get("a"), "a")
    if x <= 0:
        raise ValueError("sizes must be above 0")
    if shape == "circle":
        return f"circle r={_fmt(x)}: area {math.pi * x * x:.4f}, circumference {2 * math.pi * x:.4f}"
    if shape == "square":
        return f"square side={_fmt(x)}: area {_fmt(x * x)}, perimeter {_fmt(4 * x)}"
    y = _num(a.get("b"), "b")
    if y <= 0:
        raise ValueError("b must be above 0")
    if shape == "rectangle":
        return f"rectangle {_fmt(x)}x{_fmt(y)}: area {_fmt(x * y)}, perimeter {_fmt(2 * (x + y))}"
    if shape == "triangle":
        return f"triangle base={_fmt(x)} height={_fmt(y)}: area {_fmt(x * y / 2)}"
    if shape == "cylinder":
        return f"cylinder r={_fmt(x)} h={_fmt(y)}: volume {math.pi * x * x * y:.4f}"
    raise ValueError("shape: circle, square, rectangle, triangle (a=base,b=height), cylinder (a=r,b=h)")


# ---- text and lists ----
def text_case(a: dict[str, Any]) -> str:
    t, style = str(a.get("text") or "").strip(), str(a.get("style") or "").lower()
    if not t or len(t) > 2000:
        raise ValueError("text up to 2000 characters")
    words = re.findall(r"[A-Za-z0-9\u0600-\u06FF]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", t))
    out = {"upper": t.upper(), "lower": t.lower(), "title": t.title(), "snake": "_".join(w.lower() for w in words),
           "kebab": "-".join(w.lower() for w in words),
           "camel": "".join(w.lower() if i == 0 else w.capitalize() for i, w in enumerate(words))}.get(style)
    if out is None:
        raise ValueError("style: upper, lower, title, snake, kebab, camel")
    return out


def text_extract(a: dict[str, Any]) -> str:
    t, kind = str(a.get("text") or "")[:20000], str(a.get("kind") or "").lower()
    pats = {"emails": r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "urls": r"https?://[^\s<>\"')]+", "numbers": r"-?\d+(?:\.\d+)?",
            "hashtags": r"#\w+", "mentions": r"@\w+"}
    if kind not in pats:
        raise ValueError("kind: " + ", ".join(pats))
    found = list(dict.fromkeys(re.findall(pats[kind], t)))
    return f"{len(found)} {kind}: " + (", ".join(found[:30]) if found else "none")


def list_unique(a: dict[str, Any]) -> str:
    items = _items(a.get("items"))
    uniq = list(dict.fromkeys(items))
    return f"{len(uniq)} unique of {len(items)}: " + ", ".join(uniq[:100])


_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def _words(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ("" if n % 10 == 0 else "-" + _ONES[n % 10])
    if n < 1000:
        return _ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " and " + _words(n % 100))
    for size, name in ((10**12, "trillion"), (10**9, "billion"), (10**6, "million"), (1000, "thousand")):
        if n >= size:
            rest = n % size
            return _words(n // size) + " " + name + ("" if rest == 0 else (" and " if rest < 100 else ", ") + _words(rest))
    return ""


def number_words(a: dict[str, Any]) -> str:
    n = _int(a.get("n"), "n", -(10**15), 10**15)
    return f"{n} = {'minus ' if n < 0 else ''}{_words(abs(n))}"


def base64_codec(a: dict[str, Any]) -> str:
    t, mode = str(a.get("text") or ""), str(a.get("mode") or "encode").lower()
    if len(t) > 5000:
        raise ValueError("text up to 5000 characters")
    if mode == "encode":
        return base64.b64encode(t.encode()).decode()
    if mode == "decode":
        try:
            return base64.b64decode(t, validate=True).decode()
        except (binascii.Error, UnicodeDecodeError) as exc:
            raise ValueError("that is not valid base64 text") from exc
    raise ValueError("mode: encode or decode")


def color_convert(a: dict[str, Any]) -> str:
    v = str(a.get("value") or "").strip().lower()
    m = re.fullmatch(r"#?([0-9a-f]{6})", v)
    if m:
        r, g, b = (int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))
    else:
        m = re.fullmatch(r"(?:rgb\()?\s*(\d{1,3})\s*[, ]\s*(\d{1,3})\s*[, ]\s*(\d{1,3})\s*\)?", v)
        if not m or any(int(x) > 255 for x in m.groups()):
            raise ValueError("value like #1a2b3c or rgb(26, 43, 60)")
        r, g, b = (int(x) for x in m.groups())
    h, light, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    return f"#{r:02x}{g:02x}{b:02x} = rgb({r}, {g}, {b}) = hsl({round(h * 360)}, {round(s * 100)}%, {round(light * 100)}%)"


def ip_cidr(a: dict[str, Any]) -> str:
    try:
        net = ipaddress.ip_network(str(a.get("cidr") or "").strip(), strict=False)
    except ValueError as exc:
        raise ValueError("cidr like 192.168.1.0/24") from exc
    hosts = net.num_addresses - (2 if net.version == 4 and net.prefixlen < 31 else 0)
    return f"{net}: {net.num_addresses} addresses, {max(hosts, 0)} usable hosts, first {net[0]}, last {net[-1]}" + (f", netmask {net.netmask}" if net.version == 4 else "")


def luhn_check(a: dict[str, Any]) -> str:
    digits = re.sub(r"[\s-]", "", str(a.get("number") or ""))
    if not digits.isdigit() or not 8 <= len(digits) <= 19:
        raise ValueError("8 to 19 digits")
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return "passes the Luhn check (format only, says nothing about a real account)" if total % 10 == 0 else "fails the Luhn check"


def week_number(a: dict[str, Any]) -> str:
    d = _date(a.get("date"))
    iso = d.isocalendar()
    return f"{d.isoformat()}: ISO week {iso[1]} of {iso[0]}, day {d.timetuple().tm_yday} of {366 if (d.year % 4 == 0 and (d.year % 100 or d.year % 400 == 0)) else 365}"


TOOLS: dict[str, tuple[str, Callable[[dict[str, Any]], str]]] = {
    "hijri.convert": ('{"date": date} or {"hijri": "1448-09-01"}  (approx)', hijri_convert),
    "time.add": ('{"time": "HH:MM", "duration": "2h45m"}', time_add),
    "time.diff": ('{"from": "HH:MM", "to": "HH:MM"}', time_diff),
    "duration.format": ('{"seconds": n}  (d h m s)', duration_format),
    "bytes.convert": ('{"value": n, "from": b|kb|mb|gb|tb|kib|mib|gib|tib, "to": unit}', bytes_convert),
    "compound.interest": ('{"principal": n, "annual_rate_percent": n, "years": n, "per_year": 12}', compound_interest),
    "discount.calc": ('{"price": n, "discount_percent": n, "tax_percent": n}', discount_calc),
    "margin.calc": ('{"cost": n, "price": n}  (margin and markup)', margin_calc),
    "speed.calc": ('{"distance": n, "hours": n, "speed": n}  (give two)', speed_calc),
    "bmi.calc": ('{"kg": n, "cm": n}', bmi_calc),
    "gcd.lcm": ('{"values": list or text}', gcd_lcm),
    "prime.next": ('{"n": int}', prime_next),
    "fib.nth": ('{"n": 0..5000}', fib_nth),
    "combinatorics.calc": ('{"kind": factorial|ncr|npr, "n": n, "k": k}', combinatorics_calc),
    "quadratic.solve": ('{"a": n, "b": n, "c": n}', quadratic_solve),
    "geometry.calc": ('{"shape": circle|square|rectangle|triangle|cylinder, "a": n, "b": n}', geometry_calc),
    "text.case": ('{"text": str, "style": upper|lower|title|snake|kebab|camel}', text_case),
    "text.extract": ('{"text": str, "kind": emails|urls|numbers|hashtags|mentions}', text_extract),
    "list.unique": ('{"items": list or comma text}', list_unique),
    "number.words": ('{"n": int}  (spelled in English)', number_words),
    "base64.codec": ('{"text": str, "mode": encode|decode}', base64_codec),
    "color.convert": ('{"value": "#rrggbb" or "r,g,b"}', color_convert),
    "ip.cidr": ('{"cidr": "192.168.1.0/24"}', ip_cidr),
    "luhn.check": ('{"number": digits}  (format check only)', luhn_check),
    "week.number": ('{"date": date}  (ISO week, day of year)', week_number),
}
