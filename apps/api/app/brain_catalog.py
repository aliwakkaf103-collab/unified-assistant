"""The brain's tool catalog: families, the core set and the slim prompt listing.

The original TOOLS_PROMPT printed every schema in full; at 100+ tools that no longer fits
the prompt budget. The catalog keeps full schemas for the core set the model reaches for
most, and lists every other tool as name(arg,...) under its family, so every tool stays
discoverable while the prompt shrinks. FAMILY_PURPOSE doubles as the coverage contract:
a tool or api op whose prefix has no family fails the batch-14 pinned tests.
"""
from __future__ import annotations

import re

# prefix -> one-line purpose (brain-facing English; also printed by /tools).
# Covers every current prefix plus the batch-13 tool prefixes, so the coverage test
# keeps passing when b13/tools merges.
FAMILY_PURPOSE: dict[str, str] = {
    # owner-facing verbs (his data)
    "task": "his to-dos",
    "plan": "preview a plan without running it",
    "api": "any A30 operation",
    # live tools (network, source and time quoted)
    "web": "web search",
    "weather": "weather now, forecast and feels-like",
    "feels": "feels-like temperature",
    "fx": "exchange rates",
    "crypto": "crypto prices",
    "prayer": "prayer times",
    "holiday": "public holidays",
    "sun": "sunrise and sunset",
    "wiki": "Wikipedia summaries",
    # time and dates
    "time": "current time and time math",
    "date": "date math and calendars",
    "week": "week numbers",
    "calendar": "calendar grids",
    "duration": "durations",
    "age": "age from a birthdate",
    "due_date": "due dates",
    "tz": "time zone conversion",
    "hijri": "hijri dates (tabular estimate)",
    "eid": "countdown to Eid (tabular estimate)",
    "easter": "Easter dates, Western and Orthodox",
    "moon": "moon phases",
    "period": "cycle estimates",
    "steps": "steps and distance",
    # math and money
    "math": "exact arithmetic",
    "percent": "percentages",
    "rule": "rule of three",
    "discount": "discounts",
    "vat": "VAT",
    "margin": "margins",
    "loan": "loan payments",
    "compound": "compound interest",
    "savings": "savings goals",
    "salary": "salary conversion",
    "rent": "rent rules",
    "split": "splitting bills",
    "budget": "budget splits",
    "unit": "unit and unit-price conversion",
    "zakat": "zakat amounts",
    "inflation": "inflation",
    "fuel": "fuel economy and trip cost",
    "electricity": "electricity cost",
    # numbers and sequences
    "number": "number facts and words",
    "digit": "digit conversion",
    "roman": "roman numerals",
    "fib": "fibonacci",
    "prime": "primes",
    "gcd": "gcd and lcm",
    "quadratic": "quadratic equations",
    "combinatorics": "permutations and combinations",
    "stats": "summary statistics",
    "geometry": "geometry",
    "gpa": "GPA",
    "grade": "needed grades",
    "random": "random numbers and picks",
    "uuid": "uuid generation",
    "base": "number bases",
    # health (plain-language estimates, never medical advice)
    "bmi": "BMI",
    "bmr": "BMR",
    "macros": "macro splits",
    "water": "water intake",
    "ideal": "ideal weight range",
    "bodyfat": "body fat estimate",
    "bp": "blood pressure categories",
    "heart": "heart-rate zones",
    "sleep": "sleep cycles",
    "pace": "running pace",
    "speed": "speed math",
    # text and data
    "text": "text tools",
    "arabic": "Arabic text tools",
    "list": "list tools",
    "reading": "reading time",
    "word": "writing goals",
    "regex": "regex tests",
    "json": "JSON formatting",
    "url": "url encoding",
    "base64": "base64",
    "hash": "hashes",
    "morse": "morse code",
    "color": "color conversion",
    "password": "passwords",
    "luhn": "card-number checksums",
    "iban": "IBAN validation",
    "ip": "IP networks",
    "bytes": "byte sizes",
    "data": "download time",
    "cooking": "cooking measures",
    "paint": "paint estimates",
    "phone": "phone number info",
    "attendance": "attendance math",
    "pomodoro": "focus sessions",
    # batch 17 tools (items 389-413)
    "protein": "daily protein targets",
    "caffeine": "safe caffeine limits",
    "onerm": "one-rep max estimates",
    "plate": "barbell plate loading",
    "cgpa": "cumulative GPA",
    "zodiac": "zodiac signs",
    "chinese": "chinese zodiac",
    "leap": "leap years",
    "epoch": "unix timestamps",
    "cron": "cron schedules",
    "tiles": "tile estimates",
    "recipe": "recipe scaling",
    "size": "clothing and shoe sizes",
    "dice": "dice rolls",
    "contrast": "color contrast ratios",
    "tip": "tips",
    "currency": "currency denominations",
    "overtime": "overtime pay",
    "qibla": "qibla direction",
    # api ops (his A30 data through the web API)
    "agents": "agent definitions and runs",
    "approvals": "approval queue",
    "audit": "audit log",
    "automation": "automation switch",
    "budgets": "spend budgets",
    "contacts": "his contacts",
    "conversations": "his conversations",
    "dead_letter": "failed tasks",
    "devices": "paired phones",
    "documents": "his documents",
    "health": "platform health",
    "integrations": "connected services",
    "knowledge": "knowledge search",
    "me": "who he is",
    "memory": "his memories",
    "monitors": "site monitors",
    "notification_prefs": "notification preferences",
    "notifications": "his notifications",
    "onboarding": "setup checklist",
    "opportunities": "opportunities",
    "preferences": "his preferences",
    "projects": "his projects",
    "public": "service status",
    "quiet_hours": "quiet hours",
    "skill_quota": "skill quota",
    "skill_runs": "skill runs",
    "skill_templates": "skill templates",
    "skills": "skills",
    "soc": "security monitoring",
    "task_templates": "task templates",
    "tasks": "task detail",
    "tools": "tool list",
    "usage": "model and request usage",
    # batch 22: families for the b21 everyday tools (wording offered in the batch report for owner review).
    "watt": "watts and amps",
    "battery": "battery backup time",
    "solar": "solar panel sizing",
    "btu": "air-conditioner sizing",
    "coffee": "coffee brew ratios",
    "dough": "dough hydration math",
    "yeast": "yeast conversions",
    "oven": "oven temperatures",
    "rice": "rice water ratios",
    "race": "race time prediction",
    "elo": "chess Elo ratings",
    "note": "musical note frequencies",
    "pet": "pet age in human years",
    "amort": "loan schedules",
    "ring": "ring sizes",
    "tv": "TV viewing distance",
    "news": "latest news headlines",
    "screen": "screen pixel density",
    "aspect": "aspect ratios",
    "fraction": "fraction simplifying",
    # batch 25: families for the b25 everyday tools (wording offered in the batch report for owner review).
    "pregnancy": "pregnancy week estimates",
    "gold": "gold karat purity and price",
    "generator": "generator fuel and runtime",
    "load": "total electrical load",
    "heater": "heater sizing",
    "tank": "tank volume and fill time",
    "concrete": "concrete mixes",
    "blocks": "wall block estimates",
    "meeting": "meeting time overlap",
    "quran": "Quran reading plans",
    "meat": "meat doneness temperatures",
    "pan": "baking pan conversion",
    "pasta": "pasta water and salt",
    "sourdough": "sourdough feeding",
    "video": "video file sizes",
    "print": "photo print sizes",
    "bpm": "tempo delay times",
    "probability": "dice probabilities",
    "dial": "country calling codes",
    "quit": "savings since quitting",
}


def family_of(name: str) -> str:
    """The family of a tool or op: its dotted prefix."""
    return str(name).split(".")[0]


# Full schemas stay in the prompt for the tools the model reaches for most; everything
# else is listed as name(arg,...) under its family. Keep this list short: it is the
# expensive part of the prompt.
CORE_TOOLS: tuple[str, ...] = (
    "task.list", "task.get", "task.create", "task.retry", "task.update",
    "task.complete", "task.delete", "task.cancel",
    "time.now", "math.calc", "date.diff", "plan.preview",
    "web.search", "weather.now", "weather.forecast", "sun.times", "fx.rate",
    "crypto.price", "prayer.times", "holiday.next", "wiki.summary",
    "api",
)
CORE_SET = frozenset(CORE_TOOLS)

_ARG_NAMES = re.compile(r'"(\w+)"\s*:')


def _short(name: str, hint: str) -> str:
    """name(arg,...) from a schema hint; bare name when the tool takes no args."""
    args = _ARG_NAMES.findall(hint)
    return f"{name}({','.join(args)})" if args else name


def slim_tools_prompt(tools: dict[str, tuple[str, bool]], api_ops: dict[str, tuple[str, str, str, bool]]) -> str:
    """The prompt catalog: core tools with full schemas, the rest as short family lines,
    then the api ops. Deterministic: families and names are sorted.
    Batch 25: family lines drop the repeated dotted prefix ("date: add(...), diff(...)"
    instead of "date: date.add(...), date.diff(...)") - the family is printed once before
    the colon, which saves ~930 chars the 20000-char prompt budget needs for new tools."""
    core = " ".join(f"{k} {tools[k][0]};" for k in CORE_TOOLS if k in tools)
    families: dict[str, list[str]] = {}
    for k in sorted(tools):
        if k in CORE_SET:
            continue
        families.setdefault(family_of(k), []).append(_short(k, tools[k][0]))
    more = " More exact tools by family: " + " ".join(
        f"{fam}: {', '.join(n[len(fam) + 1:] for n in names)};" for fam, names in sorted(families.items())
    )
    ops = " api ops: " + "; ".join(f"{k} = {v[2]}" for k, v in api_ops.items()) + ". "
    return core + more + ops
