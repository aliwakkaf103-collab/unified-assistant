"""Batch 25 (TOOLS round 4): 25 pure deterministic tools - home electricity and water,
construction, kitchen, media, music, reference tables and everyday money.

Same contract as b21: ValueError on bad input (the brain then takes over), answers
state their assumptions, no network, no model calls. Names cross-checked against the
full registry (chat_actions.TOOLS union quick_answers._TOOLS union API_OPS): none
collide with an existing capability.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from typing import Any, Callable
from zoneinfo import ZoneInfo

from app.answer_tools import DEFAULT_TZ, _date, _fmt, _num
from app.answer_tools_b9 import _pos


def pregnancy_week(a: dict[str, Any]) -> str:
    """Weeks and days pregnant from the last period date, plus the estimated due date."""
    lmp = _date(a.get("lmp"), "lmp")
    today = datetime.now(ZoneInfo(DEFAULT_TZ)).date()
    days = (today - lmp).days
    if days < 0:
        raise ValueError("lmp must not be in the future")
    if days > 310:
        raise ValueError("lmp must be within the last 44 weeks")
    due = lmp + timedelta(days=280)
    left = (due - today).days
    out = f"week {days // 7} + {days % 7} days, due date about {due.isoformat()} (280 days from last period)"
    if left > 0:
        out += f", {left} days left"
    return out


_KARATS = {8: 0.333, 9: 0.375, 10: 0.417, 14: 0.585, 18: 0.750, 21: 0.875, 22: 0.916, 24: 0.999}


def gold_karat(a: dict[str, Any]) -> str:
    """Karat to purity, or price per gram from the 24k gram price."""
    karat = int(_pos(a.get("karat"), "karat", True))
    if karat not in _KARATS:
        raise ValueError("karat must be one of 8, 9, 10, 14, 18, 21, 22, 24")
    purity = _KARATS[karat]
    out = f"{karat}k gold = {_fmt(round(purity * 100, 1))}% pure"
    price24 = a.get("price24")
    if price24 not in (None, ""):
        p = _pos(price24, "price24")
        out += f"; at {_fmt(p)} per 24k gram, one {karat}k gram ~= {_fmt(round(p * purity, 2))} (before making charges)"
    return out


def generator_fuel(a: dict[str, Any]) -> str:
    """Runtime per tank and fuel per hour at a given load."""
    liters = _pos(a.get("liters"), "liters")
    load = _pos(a.get("load_w"), "load_w")
    lph = 0.12 + 0.28 * load / 1000
    hours = liters / lph
    return (f"generator at {_fmt(load)} W load: about {_fmt(round(lph, 2))} L/hour, "
            f"so {_fmt(liters)} L lasts about {_fmt(round(hours, 1))} hours (small petrol generator estimate)")


def load_calc(a: dict[str, Any]) -> str:
    """Sum of appliance watts versus a source's capacity, with a startup margin."""
    parts = [p.strip() for p in str(a.get("items") or "").split(",") if p.strip()]
    if not parts:
        raise ValueError("items must list watts, like 150,60,800")
    watts = []
    for p in parts:
        try:
            w = float(p)
        except ValueError as exc:
            raise ValueError("items must list watts, like 150,60,800") from exc
        if not math.isfinite(w) or w < 0:
            raise ValueError("items must list watts, like 150,60,800")
        watts.append(w)
    total = sum(watts)
    out = f"total load {_fmt(total)} W ({len(watts)} items)"
    cap = a.get("capacity_w")
    if cap not in (None, ""):
        c = _pos(cap, "capacity_w")
        head = c - total
        if head < 0:
            out += f"; over capacity by {_fmt(-head)} W"
        else:
            out += f"; fits in {_fmt(c)} W with {_fmt(head)} W to spare (keep ~25% extra for startup surges)"
    return out


def heater_watts(a: dict[str, Any]) -> str:
    """Heater watts for a room (counterpart to btu.ac)."""
    area = _pos(a.get("area_m2"), "area_m2")
    watts = math.ceil(area * 100 / 50) * 50
    return f"room {_fmt(area)} m2: about {_fmt(watts)} W of heating (100 W per m2, average insulation and ceiling height)"


def tank_calc(a: dict[str, Any]) -> str:
    """Tank volume from dimensions, or how long a flow takes to fill a volume."""
    if a.get("flow_lpm") not in (None, "") and a.get("volume_l") not in (None, ""):
        v = _pos(a.get("volume_l"), "volume_l")
        f = _pos(a.get("flow_lpm"), "flow_lpm")
        mins = v / f
        return f"{_fmt(v)} L at {_fmt(f)} L/min: about {_fmt(round(mins))} minutes to fill"
    length = _pos(a.get("length_cm"), "length_cm")
    width = _pos(a.get("width_cm"), "width_cm")
    height = _pos(a.get("height_cm"), "height_cm")
    liters = length * width * height / 1000
    return (f"tank {_fmt(length)}x{_fmt(width)}x{_fmt(height)} cm: {_fmt(round(liters, 1))} L "
            f"({_fmt(round(liters / 1000, 3))} m3)")


def concrete_mix(a: dict[str, Any]) -> str:
    """Cement, sand, gravel and water for a concrete volume (1:2:4 mix)."""
    m3 = _pos(a.get("m3"), "m3")
    bags = math.ceil(m3 * 7)
    return (f"for {_fmt(m3)} m3 concrete (1:2:4): about {_fmt(bags)} bags of cement (50 kg), "
            f"{_fmt(round(m3 * 0.44, 2))} m3 sand, {_fmt(round(m3 * 0.88, 2))} m3 gravel, "
            f"~{_fmt(round(m3 * 175))} L water")


def blocks_wall(a: dict[str, Any]) -> str:
    """Concrete blocks for a wall area."""
    area = _pos(a.get("area_m2"), "area_m2")
    count = math.ceil(area * 12.5)
    return (f"wall {_fmt(area)} m2: about {_fmt(count)} blocks 40x20 cm "
            "(12.5 per m2, no waste margin; add ~5% for cuts)")


def solar_payback(a: dict[str, Any]) -> str:
    """Years for a solar setup to pay for itself."""
    cost = _pos(a.get("cost"), "cost")
    monthly = _pos(a.get("monthly_kwh"), "monthly_kwh")
    price = _pos(a.get("price_per_kwh"), "price_per_kwh")
    years = cost / (monthly * price * 12)
    return (f"cost {_fmt(cost)}, saving {_fmt(monthly)} kWh/month at {_fmt(price)}/kWh: "
            f"pays back in about {_fmt(round(years, 1))} years (before maintenance)")


def battery_charge(a: dict[str, Any]) -> str:
    """Hours to charge a battery at a given current."""
    ah = _pos(a.get("ah"), "ah")
    amps = _pos(a.get("amps"), "amps")
    hours = ah / amps * 1.2
    return (f"battery {_fmt(ah)} Ah at {_fmt(amps)} A: about {_fmt(round(hours, 1))} hours "
            "(includes ~20% charging losses)")


def _hm(x: float) -> str:
    x = x % 24
    return f"{int(x)}:{int(round((x % 1) * 60)):02d}"


def meeting_overlap(a: dict[str, Any]) -> str:
    """Working-hours overlap between two UTC offsets."""
    tz1 = _num(a.get("tz1"), "tz1")
    tz2 = _num(a.get("tz2"), "tz2")
    if abs(tz1) > 14 or abs(tz2) > 14:
        raise ValueError("offsets must be between -14 and +14")
    start = max(9 + tz1, 9 + tz2)
    end = min(17 + tz1, 17 + tz2)
    if end <= start:
        return "no overlap between 9-17 in both places; someone has to take an early or late call"
    return (f"overlap {_hm(start)}-{_hm(end)} UTC: that is {_hm(start - tz1)}-{_hm(end - tz1)} for the first, "
            f"{_hm(start - tz2)}-{_hm(end - tz2)} for the second (assuming 9-17 days)")


def date_quarter(a: dict[str, Any]) -> str:
    """Which quarter a date falls in, and the days left in it."""
    d = _date(a.get("date"), "date")
    q = (d.month - 1) // 3 + 1
    end_month = q * 3
    end = date(d.year, end_month + 1, 1) - timedelta(days=1) if end_month < 12 else date(d.year, 12, 31)
    left = (end - d).days
    return f"{d.isoformat()} is in Q{q} {d.year} (ends {end.isoformat()}, {left} days left)"


def _cron_field(spec: str, lo: int, hi: int) -> set[int]:
    out: set[int] = set()
    for part in spec.split(","):
        step = 1
        if "/" in part:
            part, s = part.split("/", 1)
            if not s.isdigit() or int(s) < 1:
                raise ValueError(f"bad cron step in {spec}")
            step = int(s)
        if part in ("*", ""):
            start, end = lo, hi
        elif "-" in part:
            x, y = part.split("-", 1)
            if not (x.isdigit() and y.isdigit()):
                raise ValueError(f"bad cron range in {spec}")
            start, end = int(x), int(y)
        elif part.isdigit():
            start = end = int(part)
        else:
            raise ValueError(f"bad cron field {spec}")
        if start < lo or end > hi or start > end:
            raise ValueError(f"cron field {spec} out of range {lo}-{hi}")
        out.update(range(start, end + 1, step))
    return out


def cron_next(a: dict[str, Any]) -> str:
    """The next run times of a 5-field cron expression."""
    expr = str(a.get("expr") or "").strip()
    parts = expr.split()
    if len(parts) != 5:
        raise ValueError("use 5 fields: minute hour day-of-month month day-of-week")
    fields = [_cron_field(p, lo, hi) for p, (lo, hi) in zip(parts, [(0, 59), (0, 23), (1, 31), (1, 12), (0, 6)])]
    now = datetime.now(ZoneInfo(DEFAULT_TZ)).replace(second=0, microsecond=0) + timedelta(minutes=1)
    runs = []
    cur = now
    deadline = now + timedelta(days=366)
    while len(runs) < 5 and cur < deadline:
        dom_ok = cur.day in fields[2]
        dow_ok = (cur.weekday() + 1) % 7 in fields[4]
        day_ok = dom_ok and dow_ok
        if cur.minute in fields[0] and cur.hour in fields[1] and cur.month in fields[3] and day_ok:
            runs.append(cur.strftime("%Y-%m-%d %H:%M"))
        cur += timedelta(minutes=1)
    if not runs:
        raise ValueError("no run found in the next year; check the fields")
    return "next runs: " + ", ".join(runs)


def quran_plan(a: dict[str, Any]) -> str:
    """Pages per day to finish the Quran by a target date (604 pages)."""
    target = _date(a.get("date"), "date")
    today = datetime.now(ZoneInfo(DEFAULT_TZ)).date()
    days = (target - today).days
    if days < 1:
        raise ValueError("date must be in the future")
    per = 604 / days
    out = f"{days} days until {target.isoformat()}: read {_fmt(math.ceil(per))} pages a day to finish the Quran (604 pages)"
    if per <= 1:
        out += " - about one page a day is enough"
    return out


def pet_food(a: dict[str, Any]) -> str:
    """Daily dry-food grams for a dog or cat by weight."""
    kind = str(a.get("kind") or "dog").strip().lower()
    kg = _pos(a.get("kg"), "kg")
    if kind == "cat":
        kcal = 50 * kg
        grams = kcal / 3.6
        return f"cat {_fmt(kg)} kg: about {_fmt(round(kcal))} kcal/day, roughly {_fmt(round(grams))} g of dry food (3.6 kcal/g; healthy adult)"
    if kind != "dog":
        raise ValueError("kind must be dog or cat")
    kcal = 95 * kg ** 0.75
    grams = kcal / 3.6
    return f"dog {_fmt(kg)} kg: about {_fmt(round(kcal))} kcal/day, roughly {_fmt(round(grams))} g of dry food (3.6 kcal/g; healthy adult)"


_DONENESS = {
    "chicken": ("74", "always well done, no pink"),
    "beef": ("54-63", "54 rare, 57 medium-rare, 63 medium"),
    "steak": ("54-63", "54 rare, 57 medium-rare, 63 medium"),
    "lamb": ("60-63", "60 medium-rare, 63 medium"),
    "fish": ("63", "opaque and flakes easily"),
    "pork": ("63", "63 with a 3-minute rest"),
    "mince": ("71", "ground meat needs 71 all through"),
    "kebab": ("71", "ground meat needs 71 all through"),
}


def meat_doneness(a: dict[str, Any]) -> str:
    """Safe internal temperatures for meat."""
    kind = str(a.get("kind") or "").strip().lower()
    if kind not in _DONENESS:
        raise ValueError("kind must be one of chicken, beef, steak, lamb, fish, pork, mince, kebab")
    temp, note = _DONENESS[kind]
    return f"{kind}: internal {temp} C ({note}; food-safety guidance, use a thermometer)"


def pan_convert(a: dict[str, Any]) -> str:
    """Convert a recipe between round and square pans by area."""
    shape = str(a.get("shape") or "round").strip().lower()
    size = _pos(a.get("size_cm"), "size_cm")
    shown = int(size) if size == int(size) else _fmt(size)
    if shape == "round":
        area = math.pi * (size / 2) ** 2
        square = round(math.sqrt(area) * 2) / 2
        return (f"round {shown} cm = square {_fmt(square)} cm (same area {_fmt(round(area))} cm2); "
                "same batter, start checking 5 minutes early")
    if shape == "square":
        area = size ** 2
        round_d = round(2 * math.sqrt(area / math.pi) * 4) / 4
        return (f"square {shown} cm = round {_fmt(round_d)} cm (same area {_fmt(round(area))} cm2); "
                "same batter, start checking 5 minutes early")
    raise ValueError("shape must be round or square")


def pasta_water(a: dict[str, Any]) -> str:
    """Water and salt for a pasta amount."""
    grams = _pos(a.get("grams"), "grams")
    liters = grams / 100
    salt = round(liters * 7, 1)
    return f"pasta {_fmt(grams)} g: {_fmt(round(liters, 1))} L water with {_fmt(salt)} g salt (about 1 L and 7 g salt per 100 g)"


def sourdough_feed(a: dict[str, Any]) -> str:
    """Starter, flour and water for a feeding at a given ratio."""
    starter = _pos(a.get("starter_g"), "starter_g")
    ratio = _pos(a.get("ratio") or 5, "ratio")
    flour = starter * ratio
    water = starter * ratio
    peak = 4 if ratio <= 1 else 6 if ratio <= 5 else 10
    return (f"feed {_fmt(starter)} g starter at 1:{_fmt(ratio)}:{_fmt(ratio)}: "
            f"{_fmt(round(flour))} g flour + {_fmt(round(water))} g water "
            f"(peaks in about {peak}-12 hours at room temperature)")


def video_size(a: dict[str, Any]) -> str:
    """File size from duration and bitrate."""
    minutes = _pos(a.get("minutes"), "minutes")
    mbps = _pos(a.get("mbps"), "mbps")
    mb = mbps / 8 * 60 * minutes
    out = f"{_fmt(minutes)} min at {_fmt(mbps)} Mbps: about {_fmt(round(mb))} MB"
    if mb >= 1024:
        out += f" ({_fmt(round(mb / 1024, 2))} GB)"
    return out


def print_size(a: dict[str, Any]) -> str:
    """Largest good print from a pixel size at a DPI target."""
    w = _pos(a.get("width_px"), "width_px")
    h = _pos(a.get("height_px"), "height_px")
    dpi = _pos(a.get("dpi") or 300, "dpi")
    win, hin = w / dpi, h / dpi
    return (f"{_fmt(w)}x{_fmt(h)} px at {_fmt(dpi)} dpi: {_fmt(round(win * 2.54, 1))} x {_fmt(round(hin * 2.54, 1))} cm "
            f"({_fmt(round(win, 1))} x {_fmt(round(hin, 1))} in)")


_NOTE_MS = {"whole": 4, "half": 2, "quarter": 1, "8th": 0.5, "16th": 0.25}


def bpm_delay(a: dict[str, Any]) -> str:
    """Delay time in milliseconds per note value at a tempo."""
    bpm = _pos(a.get("bpm"), "bpm")
    quarter = 60000 / bpm
    parts = [f"{name} {_fmt(round(quarter * mult, 1))} ms" for name, mult in _NOTE_MS.items()]
    return f"at {_fmt(bpm)} bpm: " + ", ".join(parts)


def probability_dice(a: dict[str, Any]) -> str:
    """Chance of a sum of at least x on n dice with s sides."""
    n = int(_pos(a.get("n"), "n"))
    s = int(_pos(a.get("s"), "s"))
    x = int(_num(a.get("x"), "x"))
    if not (1 <= n <= 12 and 2 <= s <= 100):
        raise ValueError("use 1-12 dice with 2-100 sides")
    if x <= n:
        return f"{n}d{s} sum at least {x}: 100% (the lowest possible sum is {n})"
    if x > n * s:
        return f"{n}d{s} sum at least {x}: 0% (the highest possible sum is {n * s})"
    counts = [1]
    for _ in range(n):
        counts = [sum(counts[max(0, k - s):k + 1]) for k in range(len(counts) + s - 1)]
    total = s ** n
    favorable = sum(counts[x - n:])
    pct = favorable / total * 100
    return f"{n}d{s} sum at least {x}: {_fmt(round(pct, 2))}% ({_fmt(favorable)} of {_fmt(total)} outcomes)"


_DIAL = {
    "syria": "963", "lebanon": "961", "jordan": "962", "turkey": "90", "iraq": "964",
    "egypt": "20", "saudi arabia": "966", "saudi": "966", "uae": "971", "emirates": "971",
    "qatar": "974", "kuwait": "965", "bahrain": "973", "oman": "968", "yemen": "967",
    "palestine": "970", "germany": "49", "france": "33", "uk": "44", "britain": "44",
    "usa": "1", "us": "1", "america": "1", "canada": "1", "sweden": "46", "netherlands": "31",
    "austria": "43", "greece": "30", "cyprus": "357", "russia": "7", "ukraine": "380",
    "china": "86", "india": "91", "pakistan": "92", "iran": "98", "italy": "39",
    "spain": "34", "malaysia": "60", "indonesia": "62", "libya": "218", "tunisia": "216",
    "algeria": "213", "morocco": "212", "sudan": "249", "brazil": "55", "japan": "81",
    "south korea": "82", "korea": "82", "australia": "61", "armenia": "374", "georgia": "995",
    "denmark": "45", "norway": "47", "finland": "358", "belgium": "32", "switzerland": "41",
    "poland": "48", "romania": "40", "hungary": "36", "czechia": "420", "serbia": "381",
    "venezuela": "58", "argentina": "54", "mexico": "52", "nigeria": "234", "kenya": "254",
    "south africa": "27", "ethiopia": "251", "afghanistan": "93", "bangladesh": "880",
    "philippines": "63", "vietnam": "84", "thailand": "66", "singapore": "65",
    "new zealand": "64", "ireland": "353", "portugal": "351", "mauritania": "222",
    "somalia": "252", "djibouti": "253", "comoros": "269", "eritrea": "291",
}
_DIAL.update({"سوريا": "963", "لبنان": "961", "الاردن": "962", "تركيا": "90", "العراق": "964",
              "مصر": "20", "السعوديه": "966", "الامارات": "971", "قطر": "974", "الكويت": "965",
              "البحرين": "973", "عمان": "968", "اليمن": "967", "فلسطين": "970", "المانيا": "49",
              "فرنسا": "33", "بريطانيا": "44", "امريكا": "1", "كندا": "1", "السويد": "46",
              "هولندا": "31", "النمسا": "43", "اليونان": "30", "قبرص": "357", "روسيا": "7",
              "اوكرانيا": "380", "الصين": "86", "الهند": "91", "باكستان": "92", "ايران": "98",
              "ايطاليا": "39", "اسبانيا": "34", "ماليزيا": "60", "ليبيا": "218", "تونس": "216",
              "الجزاير": "213", "المغرب": "212", "السودان": "249", "اليابان": "81"})


def dial_code(a: dict[str, Any]) -> str:
    """The international calling code of a country."""
    country = str(a.get("country") or "").strip().lower()
    code = _DIAL.get(country)
    if code is None:
        raise ValueError("country not in the table")
    return f"the calling code for {country} is +{code}"


def quit_savings(a: dict[str, Any]) -> str:
    """Money saved since quitting a daily habit."""
    per_day = _pos(a.get("per_day"), "per_day")
    since = _date(a.get("since"), "since")
    today = datetime.now(ZoneInfo(DEFAULT_TZ)).date()
    days = (today - since).days
    if days < 0:
        raise ValueError("since must not be in the future")
    saved = per_day * days
    out = f"{days} days since {since.isoformat()}: saved {_fmt(round(saved, 2))} so far ({_fmt(per_day)}/day)"
    if days >= 30:
        out += f"; a year at this pace frees {_fmt(round(per_day * 365, 2))}"
    return out


TOOLS: dict[str, tuple[str, Callable[[dict[str, Any]], str]]] = {
    "pregnancy.week": ('{"lmp": last period date}  (weeks pregnant + due date)', pregnancy_week),
    "gold.karat": ('{"karat": 8|9|10|14|18|21|22|24, "price24": optional 24k gram price}  (purity and gram price)', gold_karat),
    "generator.fuel": ('{"liters": n, "load_w": n}  (generator runtime and L/hour)', generator_fuel),
    "load.calc": ('{"items": watts list like 150,60,800, "capacity_w": optional n}  (total load vs capacity)', load_calc),
    "heater.watts": ('{"area_m2": n}  (heater size for a room)', heater_watts),
    "tank.calc": ('{"length_cm": n, "width_cm": n, "height_cm": n or "volume_l": n + "flow_lpm": n}  (tank volume or fill time)', tank_calc),
    "concrete.mix": ('{"m3": n}  (cement/sand/gravel for concrete)', concrete_mix),
    "blocks.wall": ('{"area_m2": n}  (blocks for a wall)', blocks_wall),
    "solar.payback": ('{"cost": n, "monthly_kwh": n, "price_per_kwh": n}  (solar payback years)', solar_payback),
    "battery.charge": ('{"ah": n, "amps": n}  (battery charge time)', battery_charge),
    "meeting.overlap": ('{"tz1": utc offset, "tz2": utc offset}  (9-17 overlap of two zones)', meeting_overlap),
    "date.quarter": ('{"date": date}  (quarter and days left)', date_quarter),
    "cron.next": ('{"expr": 5-field cron}  (next 5 run times)', cron_next),
    "quran.plan": ('{"date": target date}  (pages per day to finish)', quran_plan),
    "pet.food": ('{"kg": n, "kind": dog|cat}  (daily food grams)', pet_food),
    "meat.doneness": ('{"kind": chicken|beef|steak|lamb|fish|pork|mince|kebab}  (safe internal temps)', meat_doneness),
    "pan.convert": ('{"size_cm": n, "shape": round|square}  (round <-> square pan)', pan_convert),
    "pasta.water": ('{"grams": n}  (water and salt for pasta)', pasta_water),
    "sourdough.feed": ('{"starter_g": n, "ratio": optional n default 5}  (feeding amounts)', sourdough_feed),
    "video.size": ('{"minutes": n, "mbps": n}  (video file size)', video_size),
    "print.size": ('{"width_px": n, "height_px": n, "dpi": optional n default 300}  (max print size)', print_size),
    "bpm.delay": ('{"bpm": n}  (ms per note value)', bpm_delay),
    "probability.dice": ('{"n": dice, "s": sides, "x": target sum}  (chance of at least x)', probability_dice),
    "dial.code": ('{"country": name}  (international calling code)', dial_code),
    "quit.savings": ('{"per_day": n, "since": date}  (savings since quitting)', quit_savings),
}
