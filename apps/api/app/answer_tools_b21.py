"""Batch 21 (TOOLS round 3): 25 pure deterministic tools in new domains - home
electricity, kitchen, sport, music/fun, text/encoding, color/screen, math, money.

Same contract as b17: ValueError on bad input (the brain then takes over), answers
state their assumptions, no network, no model calls. Names cross-checked against the
full 238-tool registry: none collide with an existing capability.
"""
from __future__ import annotations

import math
from typing import Any, Callable

from app.answer_tools import _fmt
from app.answer_tools_b9 import _pos


def watt_amps(a: dict[str, Any]) -> str:
    v = _pos(a.get("volts") or 220, "volts", True)
    if a.get("watts") not in (None, ""):
        w = _pos(a.get("watts"), "watts", True)
        return f"{_fmt(w)} W at {_fmt(v)} V = {_fmt(round(w / v, 2))} A"
    amps = _pos(a.get("amps"), "amps", True)
    return f"{_fmt(amps)} A at {_fmt(v)} V = {_fmt(round(amps * v, 1))} W"


def battery_backup(a: dict[str, Any]) -> str:
    wh = _pos(a.get("wh"), "wh", True)
    load = _pos(a.get("load_w"), "load_w", True)
    hours = wh * 0.85 / load
    return (f"battery {_fmt(wh)} Wh, load {_fmt(load)} W: about {_fmt(round(hours, 1))} hours "
            "(at 85% inverter efficiency; real runtime varies)")


def solar_panels(a: dict[str, Any]) -> str:
    daily = _pos(a.get("daily_wh"), "daily_wh", True)
    sun = _pos(a.get("sun_hours") or 4.5, "sun_hours", True)
    watts = daily / sun / 0.75
    return (f"for {_fmt(daily)} Wh/day with {_fmt(sun)} sun hours: about {_fmt(math.ceil(watts / 10) * 10)} W "
            "of panels (75% system losses included)")


def btu_ac(a: dict[str, Any]) -> str:
    area = _pos(a.get("area_m2"), "area_m2", True)
    btu = math.ceil(area * 600 / 500) * 500
    return f"room {_fmt(area)} m2: about {_fmt(btu)} BTU (600 BTU per m2, average insulation and ceiling height)"


def coffee_ratio(a: dict[str, Any]) -> str:
    coffee = _pos(a.get("coffee_g"), "coffee_g", True)
    ratio = _pos(a.get("ratio") or 15, "ratio", True)
    return f"{_fmt(coffee)} g coffee at 1:{_fmt(ratio)}: {_fmt(round(coffee * ratio))} g (ml) water"


def dough_hydration(a: dict[str, Any]) -> str:
    flour = _pos(a.get("flour_g"), "flour_g", True)
    hyd = _pos(a.get("hydration") or 65, "hydration", True)
    return (f"flour {_fmt(flour)} g at {_fmt(hyd)}% hydration: water {_fmt(round(flour * hyd / 100))} g, "
            f"salt {_fmt(round(flour * 0.02, 1))} g (2%), yeast {_fmt(round(flour * 0.01, 1))} g (1%)")


def yeast_convert(a: dict[str, Any]) -> str:
    grams = _pos(a.get("grams"), "grams", True)
    kind = str(a.get("kind") or "").lower()
    instant = {"instant": grams, "dry": grams / 1.33, "fresh": grams / 3.0}.get(kind)
    if instant is None:
        raise ValueError("kind must be instant, dry or fresh")
    return (f"{_fmt(grams)} g {kind} yeast = {_fmt(round(instant, 1))} g instant, "
            f"{_fmt(round(instant * 1.33, 1))} g active dry, {_fmt(round(instant * 3, 1))} g fresh")


def oven_temp(a: dict[str, Any]) -> str:
    unit = str(a.get("unit") or "").lower()
    val = _pos(a.get("value"), "value", True)
    if unit == "c":
        f = val * 9 / 5 + 32
    elif unit == "f":
        f = val
        val = (f - 32) * 5 / 9
    elif unit == "gas":
        f = 250 + val * 25
        val = (f - 32) * 5 / 9
    else:
        raise ValueError("unit must be c, f or gas")
    gas = (f - 250) / 25
    gas_txt = _fmt(round(gas)) if gas >= 1 and abs(gas - round(gas)) < 0.26 else "below gas mark 1"
    return f"{_fmt(round(val))} C = {_fmt(round(f))} F = gas mark {gas_txt}"


_RICE_WATER = {"white": 1.5, "brown": 2.25}


def rice_water(a: dict[str, Any]) -> str:
    cups = _pos(a.get("cups"), "cups", True)
    kind = str(a.get("kind") or "white").lower()
    if kind not in _RICE_WATER:
        raise ValueError("kind must be white or brown")
    return f"{_fmt(cups)} cups {kind} rice: {_fmt(round(cups * _RICE_WATER[kind], 2))} cups water (absorption method)"


def race_predict(a: dict[str, Any]) -> str:
    dist = _pos(a.get("distance_km"), "distance_km", True)
    mins = _pos(a.get("time_min"), "time_min", True)
    target = _pos(a.get("target_km"), "target_km", True)
    t2 = mins * (target / dist) ** 1.06
    return (f"from {_fmt(dist)} km in {_fmt(mins)} min: predicted {_fmt(target)} km in "
            f"{_fmt(round(t2, 1))} min (Riegel formula; assumes similar training)")


def elo_calc(a: dict[str, Any]) -> str:
    rating = _pos(a.get("rating"), "rating", True)
    opp = _pos(a.get("opponent"), "opponent", True)
    k = _pos(a.get("k") or 32, "k", True)
    score_txt = str(a.get("score") or "").lower()
    score = {"win": 1.0, "draw": 0.5, "loss": 0.0}.get(score_txt)
    if score is None:
        raise ValueError("score must be win, draw or loss")
    expected = 1 / (1 + 10 ** ((opp - rating) / 400))
    new = rating + k * (score - expected)
    return f"rating {_fmt(rating)} vs {_fmt(opp)}, {score_txt} (K={_fmt(k)}): new rating {_fmt(round(new, 1))}"


_NOTES = {"c": 0, "c#": 1, "db": 1, "d": 2, "d#": 3, "eb": 3, "e": 4, "f": 5, "f#": 6, "gb": 6,
          "g": 7, "g#": 8, "ab": 8, "a": 9, "a#": 10, "bb": 10, "b": 11}


def note_freq(a: dict[str, Any]) -> str:
    note = str(a.get("note") or "").strip().lower()
    name, oct_txt = note[:-1], note[-1:]
    if name not in _NOTES or not oct_txt.isdigit():
        raise ValueError("use a note like a4 or c#3")
    midi = (int(oct_txt) + 1) * 12 + _NOTES[name]
    freq = 440 * 2 ** ((midi - 69) / 12)
    return f"{note.upper()}: {_fmt(round(freq, 2))} Hz (A4 = 440 Hz equal temperament)"


def pet_age(a: dict[str, Any]) -> str:
    years = _pos(a.get("years"), "years", True)
    kind = str(a.get("kind") or "dog").lower()
    if kind not in ("dog", "cat"):
        raise ValueError("kind must be dog or cat")
    per = 5 if kind == "dog" else 4
    human = years * 15 if years <= 1 else (24 + (years - 2) * per if years > 2 else 24)
    return f"{_fmt(years)} {kind} years ≈ {_fmt(round(human))} human years (common approximation)"


_PLANET_YEAR = {"mercury": 0.241, "venus": 0.615, "earth": 1.0, "mars": 1.881,
                "jupiter": 11.86, "saturn": 29.46, "uranus": 84.01, "neptune": 164.8}


def age_planets(a: dict[str, Any]) -> str:
    years = _pos(a.get("years"), "years", True)
    return (f"age {_fmt(years)} Earth years: " + ", ".join(
        f"{p} {_fmt(round(years / y, 1))}" for p, y in _PLANET_YEAR.items() if p != "earth"))


_NATO = {"a": "Alfa", "b": "Bravo", "c": "Charlie", "d": "Delta", "e": "Echo", "f": "Foxtrot", "g": "Golf",
         "h": "Hotel", "i": "India", "j": "Juliett", "k": "Kilo", "l": "Lima", "m": "Mike", "n": "November",
         "o": "Oscar", "p": "Papa", "q": "Quebec", "r": "Romeo", "s": "Sierra", "t": "Tango", "u": "Uniform",
         "v": "Victor", "w": "Whiskey", "x": "X-ray", "y": "Yankee", "z": "Zulu"}


def text_spell(a: dict[str, Any]) -> str:
    text = str(a.get("text") or "").strip().lower()
    if not text or len(text) > 40:
        raise ValueError("give 1-40 latin letters")
    words = [_NATO.get(ch) for ch in text if ch.isalpha()]
    if not words:
        raise ValueError("no latin letters to spell")
    return " ".join(w for w in words if w)


def text_caesar(a: dict[str, Any]) -> str:
    text = str(a.get("text") or "")
    shift = int(_pos(a.get("shift"), "shift", True))
    if not text:
        raise ValueError("text is required")
    out = []
    for ch in text:
        if "a" <= ch <= "z":
            out.append(chr((ord(ch) - 97 + shift) % 26 + 97))
        elif "A" <= ch <= "Z":
            out.append(chr((ord(ch) - 65 + shift) % 26 + 65))
        else:
            out.append(ch)
    return f"shift {_fmt(shift)}: {''.join(out)}"


def text_binary(a: dict[str, Any]) -> str:
    text = str(a.get("text") or "").strip()
    if not text:
        raise ValueError("text is required")
    if set(text) <= {"0", "1", " "} and len(text.replace(" ", "")) % 8 == 0:
        chars = [chr(int(b, 2)) for b in text.split()]
        return f"binary -> text: {''.join(chars)}"
    if len(text) > 60:
        raise ValueError("text too long (60 max)")
    return "text -> binary: " + " ".join(f"{ord(ch):08b}" for ch in text)


def color_mix(a: dict[str, Any]) -> str:
    def _parse(h: Any) -> tuple[int, int, int]:
        s = str(h or "").strip().lstrip("#")
        if len(s) != 6:
            raise ValueError("use 6-digit hex colors like ff8800")
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)

    c1, c2 = _parse(a.get("color1")), _parse(a.get("color2"))
    mixed = tuple((x + y) // 2 for x, y in zip(c1, c2))
    return f"mix: #{mixed[0]:02x}{mixed[1]:02x}{mixed[2]:02x} (simple average of the two colors)"


def screen_ppi(a: dict[str, Any]) -> str:
    w = _pos(a.get("width_px"), "width_px", True)
    h = _pos(a.get("height_px"), "height_px", True)
    diag = _pos(a.get("diagonal_in"), "diagonal_in", True)
    ppi = math.sqrt(w * w + h * h) / diag
    return f"{_fmt(w)}x{_fmt(h)} at {_fmt(diag)} in: {_fmt(round(ppi))} PPI"


def aspect_ratio(a: dict[str, Any]) -> str:
    w = _pos(a.get("width"), "width", True)
    h = _pos(a.get("height"), "height", True)
    g = math.gcd(int(w), int(h))
    out = f"{_fmt(w)}x{_fmt(h)} = {int(w // g)}:{int(h // g)}"
    if a.get("target_w") not in (None, ""):
        tw = _pos(a.get("target_w"), "target_w", True)
        out += f"; at width {_fmt(tw)} the height is {_fmt(round(tw * h / w, 1))}"
    return out


def fraction_simplify(a: dict[str, Any]) -> str:
    num = int(_pos(a.get("num"), "num", True))
    den = int(_pos(a.get("den"), "den", True))
    g = math.gcd(num, den)
    sn, sd = num // g, den // g
    out = f"{num}/{den}"
    if g > 1:
        out += f" = {sn}/{sd}"
    else:
        out += " is already in lowest terms"
    return out + f" ({_fmt(round(num / den, 4))})"


def amort_table(a: dict[str, Any]) -> str:
    principal = _pos(a.get("principal"), "principal", True)
    rate = _pos(a.get("rate"), "rate", True) / 100 / 12
    months = int(_pos(a.get("months"), "months", True))
    if months > 480:
        raise ValueError("months must be 480 or less")
    pay = principal * rate / (1 - (1 + rate) ** -months) if rate else principal / months
    rows, bal = [], principal
    for i in range(1, min(3, months) + 1):
        interest = bal * rate
        bal -= pay - interest
        rows.append(f"month {i}: interest {_fmt(round(interest, 2))}, balance {_fmt(round(bal, 2))}")
    total = pay * months
    return (f"loan {_fmt(principal)} at {_fmt(rate * 1200)}%/yr for {months} months: payment {_fmt(round(pay, 2))}/mo, "
            f"total {_fmt(round(total, 2))}, interest {_fmt(round(total - principal, 2))}. " + "; ".join(rows))


def ring_size(a: dict[str, Any]) -> str:
    circ = _pos(a.get("circumference_mm"), "circumference_mm", True)
    diameter = circ / math.pi
    us = (diameter - 11.63) / 0.8128
    if not 0 <= us <= 16:
        raise ValueError("circumference out of the usual ring range")
    return f"finger circumference {_fmt(circ)} mm: US size about {_fmt(round(us * 2) / 2)} (approximate; jewelers size exactly)"


def tv_distance(a: dict[str, Any]) -> str:
    diag = _pos(a.get("diagonal_in"), "diagonal_in", True)
    lo, hi = diag * 2.54 * 1.2 / 100, diag * 2.54 * 1.8 / 100
    return f"TV {_fmt(diag)} in: sit about {_fmt(round(lo, 1))}-{_fmt(round(hi, 1))} m away (4K rule of thumb)"


def grade_letter(a: dict[str, Any]) -> str:
    pct = _pos(a.get("percent"), "percent", True)
    if pct > 100:
        raise ValueError("percent must be 0-100")
    letter = "A" if pct >= 90 else "B" if pct >= 80 else "C" if pct >= 70 else "D" if pct >= 60 else "F"
    return f"{_fmt(pct)}% = {letter} (standard 90/80/70/60 scale)"


# Planner registry (batch 22): same (hint, fn) shape as b9/b13/b17, so chat_actions
# picks these up and the brain can route to them instead of improvising.
TOOLS: dict[str, tuple[str, Callable[[dict[str, Any]], str]]] = {
    "watt.amps": ('{"watts": n or "amps": n, "volts": optional n default 220}  (watts <-> amps)', watt_amps),
    "battery.backup": ('{"wh": battery watt-hours, "load_w": load watts}  (backup hours estimate)', battery_backup),
    "solar.panels": ('{"daily_wh": n, "sun_hours": optional n default 4.5}  (panel watts needed)', solar_panels),
    "btu.ac": ('{"area_m2": n}  (AC size for a room)', btu_ac),
    "coffee.ratio": ('{"coffee_g": n, "ratio": optional n default 15}  (brew water grams)', coffee_ratio),
    "dough.hydration": ('{"flour_g": n, "hydration": optional % default 65}  (baker water/salt/yeast grams)', dough_hydration),
    "yeast.convert": ('{"grams": n, "kind": instant|dry|fresh}  (yeast type conversion)', yeast_convert),
    "oven.temp": ('{"value": n, "unit": c|f|gas}  (oven C/F/gas-mark conversion)', oven_temp),
    "rice.water": ('{"cups": n, "kind": optional white|brown}  (rice water ratio)', rice_water),
    "race.predict": ('{"distance_km": n, "time_min": n, "target_km": n}  (race time prediction, Riegel)', race_predict),
    "elo.calc": ('{"rating": n, "opponent": n, "score": win|draw|loss, "k": optional 32}  (new chess Elo)', elo_calc),
    "note.freq": ('{"note": like a4 or c#3}  (musical note frequency)', note_freq),
    "pet.age": ('{"years": n, "kind": dog|cat}  (pet years in human years)', pet_age),
    "age.planets": ('{"years": n}  (age on other planets)', age_planets),
    "text.spell": ('{"text": latin letters}  (NATO phonetic spelling)', text_spell),
    "text.caesar": ('{"text": str, "shift": n}  (Caesar cipher)', text_caesar),
    "text.binary": ('{"text": str or binary bytes}  (text <-> binary)', text_binary),
    "color.mix": ('{"color1": hex, "color2": hex}  (average of two colors)', color_mix),
    "screen.ppi": ('{"width_px": n, "height_px": n, "diagonal_in": n}  (screen pixel density)', screen_ppi),
    "aspect.ratio": ('{"width": n, "height": n, "target_w": optional n}  (ratio simplify + scaling)', aspect_ratio),
    "fraction.simplify": ('{"num": n, "den": n}  (lowest terms + decimal)', fraction_simplify),
    "amort.table": ('{"principal": n, "rate": annual %, "months": n}  (loan schedule, first rows)', amort_table),
    "ring.size": ('{"circumference_mm": n}  (US ring size estimate)', ring_size),
    "tv.distance": ('{"diagonal_in": n}  (TV viewing distance)', tv_distance),
    "grade.letter": ('{"percent": n}  (percentage to letter grade)', grade_letter),
}
