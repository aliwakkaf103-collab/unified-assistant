"""Program batch 9: 25 exact local answer tools (money, health, school, converters).
Same contract as answer_tools: pure, one short line, ValueError on bad input."""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from typing import Any, Callable

from app.answer_tools import _date, _fmt, _num


def _pos(v: Any, name: str, allow_zero: bool = False) -> float:
    x = _num(v, name)
    if x < 0 or (x == 0 and not allow_zero):
        raise ValueError(f"{name} must be positive")
    return x


def zakat_calc(a: dict[str, Any]) -> str:
    wealth = _pos(a.get("wealth"), "wealth")
    nisab = a.get("nisab")
    if nisab is not None and wealth < _pos(nisab, "nisab"):
        return f"wealth {_fmt(wealth)} is below nisab {_fmt(_num(nisab))}; no zakat due"
    return f"zakat due {_fmt(round(wealth * 0.025, 2))} (2.5% of {_fmt(wealth)})"


def vat_calc(a: dict[str, Any]) -> str:
    amount, rate = _pos(a.get("amount"), "amount", True), _pos(a.get("rate_percent"), "rate_percent", True)
    mode = str(a.get("mode") or "add").lower()
    if mode == "add":
        return f"net {_fmt(amount)} + {rate}% VAT = gross {_fmt(round(amount * (1 + rate / 100), 2))}"
    if mode == "remove":
        net = amount / (1 + rate / 100) if rate else amount
        return f"gross {_fmt(amount)} - {rate}% VAT = net {_fmt(round(net, 2))} (VAT {_fmt(round(amount - net, 2))})"
    raise ValueError("mode must be add or remove")


def fuel_trip_cost(a: dict[str, Any]) -> str:
    km = _pos(a.get("distance_km"), "distance_km")
    l100 = _pos(a.get("liters_per_100km"), "liters_per_100km")
    price = _pos(a.get("price_per_liter"), "price_per_liter")
    if str(a.get("round_trip") or "").lower() in ("1", "true", "yes"):
        km *= 2
    liters = km * l100 / 100
    return f"{_fmt(km)} km needs {_fmt(round(liters, 2))} L, cost {_fmt(round(liters * price, 2))}"


def fuel_economy(a: dict[str, Any]) -> str:
    km, liters = _pos(a.get("km"), "km"), _pos(a.get("liters"), "liters")
    return f"{_fmt(round(liters / km * 100, 2))} L/100km, {_fmt(round(km / liters, 2))} km/L"


def electricity_cost(a: dict[str, Any]) -> str:
    w = _pos(a.get("watts"), "watts")
    h = _pos(a.get("hours_per_day"), "hours_per_day")
    days = _pos(a.get("days") or 1, "days")
    price = _pos(a.get("price_per_kwh"), "price_per_kwh", True)
    kwh = w / 1000 * h * days
    return f"{_fmt(round(kwh, 3))} kWh over {_fmt(days)} day(s), cost {_fmt(round(kwh * price, 2))}"


def inflation_calc(a: dict[str, Any]) -> str:
    amount = _pos(a.get("amount"), "amount", True)
    rate = _pos(a.get("annual_rate_percent"), "annual_rate_percent", True)
    years = _pos(a.get("years"), "years")
    mode = str(a.get("mode") or "forward").lower()
    factor = (1 + rate / 100) ** years
    if mode == "forward":
        return f"{_fmt(amount)} today = {_fmt(round(amount * factor, 2))} after {_fmt(years)} years at {rate}%"
    if mode == "backward":
        return f"{_fmt(amount)} in {_fmt(years)} years = {_fmt(round(amount / factor, 2))} today at {rate}%"
    raise ValueError("mode must be forward or backward")


def savings_goal(a: dict[str, Any]) -> str:
    target = _pos(a.get("target"), "target")
    months = a.get("months")
    if months is None:
        by = _date(a.get("by"), "by")
        today = datetime.now().date()
        months = max(1, (by.year - today.year) * 12 + by.month - today.month)
    n = int(_num(months, "months"))
    if n < 1 or n > 1200:
        raise ValueError("months must be 1..1200")
    rate = _pos(a.get("annual_return_percent") or 0, "annual_return_percent", True)
    if rate == 0:
        pmt = target / n
    else:
        r = rate / 1200
        pmt = target * r / ((1 + r) ** n - 1)
    return f"save {_fmt(round(pmt, 2))} per month for {n} months to reach {_fmt(target)}"


def salary_convert(a: dict[str, Any]) -> str:
    amount = _pos(a.get("amount"), "amount", True)
    period = str(a.get("period") or "month").lower()
    hpw = _pos(a.get("hours_per_week") or 40, "hours_per_week")
    wpy = _pos(a.get("weeks_per_year") or 52, "weeks_per_year")
    yearly = {"year": amount, "month": amount * 12, "hour": amount * hpw * wpy}.get(period)
    if yearly is None:
        raise ValueError("period must be year, month or hour")
    return f"yearly {_fmt(round(yearly, 2))}, monthly {_fmt(round(yearly / 12, 2))}, hourly {_fmt(round(yearly / (hpw * wpy), 2))}"


def rent_rule(a: dict[str, Any]) -> str:
    income = _pos(a.get("monthly_income"), "monthly_income")
    pct = _pos(a.get("percent") or 30, "percent")
    if pct > 100:
        raise ValueError("percent must be 1..100")
    out = f"affordable rent up to {_fmt(round(income * pct / 100, 2))} per month ({_fmt(pct)}% rule)"
    rent = a.get("rent")
    if rent is not None:
        out += f"; rent {_fmt(_num(rent))} is {_fmt(round(_num(rent) / income * 100, 1))}% of income"
    return out


_BMR_ACTIVITY = {"sedentary": 1.2, "light": 1.375, "moderate": 1.55, "active": 1.725, "athlete": 1.9}


def bmr_calc(a: dict[str, Any]) -> str:
    kg, cm = _pos(a.get("kg"), "kg"), _pos(a.get("cm"), "cm")
    age = _pos(a.get("age"), "age")
    sex = str(a.get("sex") or "").lower()
    if sex in ("male", "m"):
        bmr = 10 * kg + 6.25 * cm - 5 * age + 5
    elif sex in ("female", "f"):
        bmr = 10 * kg + 6.25 * cm - 5 * age - 161
    else:
        raise ValueError("sex must be male or female")
    activity = str(a.get("activity") or "sedentary").lower()
    if activity not in _BMR_ACTIVITY:
        raise ValueError("activity must be one of " + ", ".join(_BMR_ACTIVITY))
    return f"BMR {_fmt(round(bmr))} kcal/day, TDEE {_fmt(round(bmr * _BMR_ACTIVITY[activity]))} kcal/day ({activity})"


_MACROS = {"maintain": (30, 40, 30), "loss": (40, 30, 30), "gain": (25, 50, 25)}


def macros_calc(a: dict[str, Any]) -> str:
    cal = _pos(a.get("calories"), "calories")
    goal = str(a.get("goal") or "maintain").lower()
    if goal not in _MACROS:
        raise ValueError("goal must be maintain, loss or gain")
    p, c, f = _MACROS[goal]
    return (f"{goal}: protein {_fmt(round(cal * p / 100 / 4))} g, carbs {_fmt(round(cal * c / 100 / 4))} g, "
            f"fat {_fmt(round(cal * f / 100 / 9))} g ({p}/{c}/{f})")


def _hms(v: Any, name: str) -> float:
    parts = str(v).strip().split(":")
    try:
        nums = [float(x) for x in parts]
    except ValueError as exc:
        raise ValueError(f"{name} must be MM:SS or H:MM:SS") from exc
    if len(nums) == 2:
        return nums[0] * 60 + nums[1]
    if len(nums) == 3:
        return nums[0] * 3600 + nums[1] * 60 + nums[2]
    raise ValueError(f"{name} must be MM:SS or H:MM:SS")


def _clock(seconds: float) -> str:
    s = int(round(seconds))
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def pace_calc(a: dict[str, Any]) -> str:
    km = _pos(a.get("distance_km"), "distance_km")
    secs = _hms(a.get("time"), "time")
    if secs <= 0:
        raise ValueError("time must be positive")
    out = f"pace {_clock(secs / km)} per km, speed {_fmt(round(km / secs * 3600, 2))} km/h"
    if a.get("target_km") is not None:
        t = _pos(a.get("target_km"), "target_km")
        out += f"; {_fmt(t)} km at that pace = {_clock(secs / km * t)}"
    return out


def sleep_cycles(a: dict[str, Any]) -> str:
    def parse(v: Any) -> int:
        parts = str(v).strip().split(":")
        if len(parts) != 2:
            raise ValueError("time must be HH:MM")
        h, m = int(parts[0]), int(parts[1])
        if not (0 <= h <= 23 and 0 <= m <= 59):
            raise ValueError("time must be HH:MM")
        return h * 60 + m

    cycle, fall = 90, 15
    if a.get("bedtime") is not None:
        t = parse(a.get("bedtime"))
        wakes = [f"{(t + fall + n * cycle) % 1440 // 60:02d}:{(t + fall + n * cycle) % 60:02d}" for n in (4, 5, 6)]
        return f"wake at {', '.join(wakes)} (4, 5 or 6 cycles + 15 min to fall asleep)"
    if a.get("wake") is not None:
        t = parse(a.get("wake"))
        beds = [f"{(t - fall - n * cycle) % 1440 // 60:02d}:{(t - fall - n * cycle) % 60:02d}" for n in (6, 5, 4)]
        return f"sleep at {', '.join(beds)} (6, 5 or 4 cycles + 15 min to fall asleep)"
    raise ValueError("give bedtime or wake")


def due_date_calc(a: dict[str, Any]) -> str:
    lmp = _date(a.get("last_period"), "last_period")
    due = lmp + timedelta(days=280)
    today = datetime.now().date()
    weeks = (today - lmp).days // 7
    out = f"due date {due} ({due:%A})"
    if lmp <= today <= due:
        out += f"; week {weeks} of pregnancy"
    return out


def grade_needed(a: dict[str, Any]) -> str:
    current = _pos(a.get("current_percent"), "current_percent", True)
    weight = _pos(a.get("final_weight_percent"), "final_weight_percent")
    target = _pos(a.get("target_percent"), "target_percent", True)
    if weight > 100:
        raise ValueError("final_weight_percent must be 1..100")
    need = (target - current * (1 - weight / 100)) / (weight / 100)
    if need > 100:
        return f"needs {_fmt(round(need, 1))}% on the final - not reachable; best possible is {_fmt(round(current * (1 - weight / 100) + weight, 1))}%"
    if need <= 0:
        return f"target already secured; even 0% on the final gives {_fmt(round(current * (1 - weight / 100), 1))}%"
    return f"need {_fmt(round(need, 1))}% on the final to reach {target}%"


_GPA = {"A": 4.0, "A-": 3.7, "B+": 3.3, "B": 3.0, "B-": 2.7, "C+": 2.3, "C": 2.0, "C-": 1.7, "D+": 1.3, "D": 1.0, "F": 0.0}


def gpa_calc(a: dict[str, Any]) -> str:
    courses = a.get("courses")
    if not isinstance(courses, list) or not courses:
        raise ValueError("courses must be a list of {credits, grade}")
    tot_c, tot_p = 0.0, 0.0
    for c in courses[:50]:
        cr = _pos(c.get("credits"), "credits")
        g = c.get("grade")
        pts = _GPA.get(str(g).upper()) if not isinstance(g, (int, float)) else float(g)
        if pts is None:
            raise ValueError(f"unknown grade {g}; use A..F letters or points 0-4")
        if not (0 <= pts <= 4.3):
            raise ValueError("grade points must be 0..4")
        tot_c += cr
        tot_p += cr * pts
    return f"GPA {_fmt(round(tot_p / tot_c, 2))} over {_fmt(tot_c)} credits"


def reading_time(a: dict[str, Any]) -> str:
    words = len(str(a.get("text") or "").split())
    if not words:
        raise ValueError("text is empty")
    wpm = _pos(a.get("wpm") or 200, "wpm")
    secs = words / wpm * 60
    return f"{words} words at {_fmt(wpm)} wpm = about {_clock(secs)}"


_QIBLA_CITIES = {
    "damascus": (33.5138, 36.2765), "aleppo": (36.2021, 37.1343), "homs": (34.7324, 36.7137),
    "latakia": (35.5137, 35.7838), "beirut": (33.8938, 35.5018), "amman": (31.9539, 35.9106),
    "jerusalem": (31.7683, 35.2137), "baghdad": (33.3152, 44.3661), "cairo": (30.0444, 31.2357),
    "istanbul": (41.0082, 28.9784), "riyadh": (24.7136, 46.6753), "jeddah": (21.4858, 39.1925),
    "dubai": (25.2048, 55.2708), "doha": (25.2854, 51.5310), "medina": (24.5247, 39.5692),
}


def qibla_direction(a: dict[str, Any]) -> str:
    if a.get("lat") is not None and a.get("lon") is not None:
        lat, lon = _num(a.get("lat"), "lat"), _num(a.get("lon"), "lon")
    else:
        city = str(a.get("city") or "").strip().lower()
        if city not in _QIBLA_CITIES:
            raise ValueError("unknown city; give lat and lon, or one of: " + ", ".join(sorted(_QIBLA_CITIES)))
        lat, lon = _QIBLA_CITIES[city]
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("lat must be -90..90, lon -180..180")
    k_lat = math.radians(21.4225)
    lat_r = math.radians(lat)
    d_lon = math.radians(39.8262) - math.radians(lon)
    y = math.sin(d_lon)
    x = math.cos(lat_r) * math.tan(k_lat) - math.sin(lat_r) * math.cos(d_lon)
    bearing = (math.degrees(math.atan2(y, x)) + 360) % 360
    return f"qibla bearing {_fmt(round(bearing, 1))} degrees from true north"


_SYNODIC = 29.53058867
_REF_NEW = date(2000, 1, 6)  # new moon 2000-01-06 18:14 UTC
_PHASES = ["new moon", "waxing crescent", "first quarter", "waxing gibbous", "full moon", "waning gibbous", "last quarter", "waning crescent"]


def moon_phase(a: dict[str, Any]) -> str:
    d = _date(a.get("date") or "today")
    age = ((d - _REF_NEW).days + 0.76) % _SYNODIC
    illum = (1 - math.cos(2 * math.pi * age / _SYNODIC)) / 2
    idx = int((age / _SYNODIC) * 8 + 0.5) % 8
    return f"{_PHASES[idx]}, {round(illum * 100)}% illuminated (approximate)"


_IBAN_LEN = {"AE": 23, "AT": 20, "BH": 22, "CH": 21, "DE": 22, "EG": 29, "ES": 24, "FR": 27, "GB": 22, "IL": 23,
             "IQ": 23, "IT": 27, "JO": 30, "KW": 30, "LB": 28, "NL": 18, "PS": 29, "QA": 29, "SA": 24, "TR": 26}


def iban_validate(a: dict[str, Any]) -> str:
    iban = "".join(str(a.get("iban") or "").split()).upper()
    if len(iban) < 15 or len(iban) > 34 or not iban[:2].isalpha() or not iban[2:4].isdigit():
        raise ValueError("not an IBAN shape (CC + 2 check digits + BBAN)")
    rearr = iban[4:] + iban[:4]
    digits = "".join(str(ord(ch) - 55) if ch.isalpha() else ch for ch in rearr)
    if not digits.isdigit():
        raise ValueError("IBAN contains invalid characters")
    rem = 0
    for ch in digits:
        rem = (rem * 10 + int(ch)) % 97
    ok = rem == 1
    cc = iban[:2]
    want = _IBAN_LEN.get(cc)
    out = f"{'valid' if ok else 'INVALID'} checksum; country {cc}"
    if want:
        out += f"; length {len(iban)} {'ok' if len(iban) == want else f'should be {want}'}"
    return out


def password_strength(a: dict[str, Any]) -> str:
    pw = a.get("password")
    if pw is not None:
        pw = str(pw)
        size = 0
        size += 26 if any(c.islower() for c in pw) else 0
        size += 26 if any(c.isupper() for c in pw) else 0
        size += 10 if any(c.isdigit() for c in pw) else 0
        size += 33 if any(not c.isalnum() for c in pw) else 0
        n = len(pw)
    else:
        n = int(_pos(a.get("length"), "length"))
        size = int(_pos(a.get("charset_size") or 62, "charset_size"))
    if n < 1 or size < 2:
        raise ValueError("length must be >= 1 and charset >= 2")
    entropy = n * math.log2(size)
    seconds = 2 ** entropy / 1e10
    label = "weak" if entropy < 40 else "fair" if entropy < 60 else "strong" if entropy < 80 else "excellent"
    years = seconds / 31557600
    span = f"{_fmt(round(years))} years" if years >= 1 else (f"{_fmt(round(seconds / 86400, 1))} days" if seconds >= 86400 else f"{_clock(seconds)}")
    return f"entropy {round(entropy)} bits ({label}); offline crack at 1e10 guesses/s about {span}"


_MORSE = {
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.", "G": "--.", "H": "....", "I": "..", "J": ".---",
    "K": "-.-", "L": ".-..", "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.", "S": "...", "T": "-",
    "U": "..-", "V": "...-", "W": ".--", "X": "-..-", "Y": "-.--", "Z": "--..",
    "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-", "5": ".....", "6": "-....", "7": "--...", "8": "---..", "9": "----.",
    ".": ".-.-.-", ",": "--..--", "?": "..--..", "'": ".----.", "!": "-.-.--", "/": "-..-.", "(": "-.--.", ")": "-.--.-",
    "@": ".--.-.", ":": "---...", "=": "-...-", "+": ".-.-.", "-": "-....-",
}
_MORSE_REV = {v: k for k, v in _MORSE.items()}


def morse_codec(a: dict[str, Any]) -> str:
    text = str(a.get("text") or "")
    if not text.strip():
        raise ValueError("text is empty")
    if set(text) <= set(".-/ "):
        words = []
        for word in text.strip().split(" / "):
            letters = []
            for code in word.split():
                if code not in _MORSE_REV:
                    raise ValueError(f"unknown morse code {code!r}")
                letters.append(_MORSE_REV[code])
            words.append("".join(letters))
        return " ".join(words)
    out = []
    for ch in text.upper():
        if ch == " ":
            out.append("/")
        elif ch in _MORSE:
            out.append(_MORSE[ch])
        else:
            raise ValueError(f"no morse for {ch!r}")
    return " ".join(out).replace(" / ", " / ")


def url_codec(a: dict[str, Any]) -> str:
    from urllib.parse import quote, unquote
    text = str(a.get("text") or "")
    mode = str(a.get("mode") or "encode").lower()
    if mode == "encode":
        return quote(text, safe="")
    if mode == "decode":
        return unquote(text)
    raise ValueError("mode must be encode or decode")


_INGREDIENTS = {"flour": 120, "sugar": 200, "brown sugar": 220, "rice": 185, "butter": 227, "oil": 218,
                "milk": 245, "honey": 340, "water": 236, "oats": 90, "cocoa": 100, "powdered sugar": 120}
_CUP_UNITS = {"cup": 1.0, "tbsp": 1 / 16, "tsp": 1 / 48, "ml": 1 / 236.5882365}


def cooking_convert(a: dict[str, Any]) -> str:
    amount = _pos(a.get("amount"), "amount", True)
    frm, to = str(a.get("from") or "").lower(), str(a.get("to") or "").lower()
    if frm not in _CUP_UNITS and frm != "g" or to not in _CUP_UNITS and to != "g":
        raise ValueError("units must be cup, tbsp, tsp, ml or g")
    ing = str(a.get("ingredient") or "").lower()
    if (frm == "g" or to == "g") and ing not in _INGREDIENTS:
        raise ValueError("grams need an ingredient: " + ", ".join(sorted(_INGREDIENTS)))
    cups = amount / _INGREDIENTS[ing] * 1.0 if frm == "g" else amount * _CUP_UNITS[frm]
    if to == "g":
        grams = cups * _INGREDIENTS[ing]
        return f"{_fmt(amount)} {frm} {ing} = {_fmt(round(grams, 1))} g"
    result = cups / _CUP_UNITS[to]
    return f"{_fmt(amount)} {frm} = {_fmt(round(result, 2))} {to}"


_DATA = {"b": 1.0, "kb": 1e3, "mb": 1e6, "gb": 1e9, "tb": 1e12}


def data_download_time(a: dict[str, Any]) -> str:
    size = _pos(a.get("size"), "size", True)
    unit = str(a.get("unit") or "mb").lower()
    if unit not in _DATA:
        raise ValueError("unit must be b, kb, mb, gb or tb")
    mbps = _pos(a.get("mbps"), "mbps")
    secs = size * _DATA[unit] * 8 / (mbps * 1e6)
    return f"{_fmt(size)} {unit} at {_fmt(mbps)} Mbps = about {_clock(secs)}"


TOOLS: dict[str, tuple[str, Callable[[dict[str, Any]], str]]] = {
    "zakat.calc": ('{"wealth": n, "nisab": optional n}  (2.5% if above nisab)', zakat_calc),
    "vat.calc": ('{"amount": n, "rate_percent": n, "mode": add|remove}', vat_calc),
    "fuel.trip_cost": ('{"distance_km": n, "liters_per_100km": n, "price_per_liter": n, "round_trip": opt bool}', fuel_trip_cost),
    "fuel.economy": ('{"km": n, "liters": n}  (L/100km and km/L)', fuel_economy),
    "electricity.cost": ('{"watts": n, "hours_per_day": n, "days": n, "price_per_kwh": n}', electricity_cost),
    "inflation.calc": ('{"amount": n, "annual_rate_percent": n, "years": n, "mode": forward|backward}', inflation_calc),
    "savings.goal": ('{"target": n, "months": n or "by": date, "annual_return_percent": opt}', savings_goal),
    "salary.convert": ('{"amount": n, "period": year|month|hour, "hours_per_week": opt, "weeks_per_year": opt}', salary_convert),
    "rent.rule": ('{"monthly_income": n, "percent": opt 30, "rent": opt n}', rent_rule),
    "bmr.calc": ('{"kg": n, "cm": n, "age": n, "sex": male|female, "activity": sedentary|light|moderate|active|athlete}', bmr_calc),
    "macros.calc": ('{"calories": n, "goal": maintain|loss|gain}  (protein/carbs/fat grams)', macros_calc),
    "pace.calc": ('{"distance_km": n, "time": "MM:SS", "target_km": opt}  (pace per km)', pace_calc),
    "sleep.cycles": ('{"bedtime": "HH:MM"} or {"wake": "HH:MM"}  (90-min cycles)', sleep_cycles),
    "due_date.calc": ('{"last_period": date}  (due date, Naegele)', due_date_calc),
    "grade.needed": ('{"current_percent": n, "final_weight_percent": n, "target_percent": n}', grade_needed),
    "gpa.calc": ('{"courses": [{"credits": n, "grade": "A" or 3.7}]}  (weighted 4.0 GPA)', gpa_calc),
    "reading.time": ('{"text": str, "wpm": opt 200}', reading_time),
    "qibla.direction": ('{"city": str} or {"lat": n, "lon": n}  (bearing from north)', qibla_direction),
    "moon.phase": ('{"date": optional date}  (phase and illumination, approx)', moon_phase),
    "iban.validate": ('{"iban": str}  (mod-97 checksum, country, length)', iban_validate),
    "password.strength": ('{"password": str} or {"length": n, "charset_size": n}  (entropy, local only)', password_strength),
    "morse.codec": ('{"text": str}  (text <-> international morse)', morse_codec),
    "url.codec": ('{"text": str, "mode": encode|decode}', url_codec),
    "cooking.convert": ('{"amount": n, "from": cup|tbsp|tsp|ml|g, "to": unit, "ingredient": for grams}', cooking_convert),
    "data.download_time": ('{"size": n, "unit": mb|gb, "mbps": n}', data_download_time),
}
