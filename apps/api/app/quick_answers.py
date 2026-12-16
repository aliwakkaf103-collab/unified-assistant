"""Model-free routing of common live questions: weather, exchange rates, crypto, prayer times, holidays, 'who/what is X'.
No model call, so no free-tier quota and one predictable answer. Anything that does not match clearly returns None and goes to the brain."""
from __future__ import annotations

import re
from typing import Callable

import ast
import operator

from app import answer_tools, live_tools
from app import self_knowledge
from app import answer_tools_b9
from app import answer_tools_b13
from app import answer_tools_b17
from app import answer_tools_b21
from app import answer_tools_b25

_D = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_AR_NORM = str.maketrans("أإآىة", "اايي" + "ه")


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", (t or "").translate(_D).translate(_AR_NORM)).strip(" ?؟!.،,").lower()


_PLACE = r"([^\d?؟!.،,]{2,40})"
_WEATHER = [
    re.compile(r"^(?:what(?:'s| is) the )?weather(?: like)?(?: today| now| right now)?(?: in| at| for)? " + _PLACE + r"$"),
    re.compile(r"^(?:how(?:'s| is) the )?weather in " + _PLACE + r"(?: today| now)?$"),
    re.compile(r"^(?:بدي اعرف |بدي |كيفك |قلي |خبرني عن |شو اخبار |كيف )?(?:كيف |شو |ايش |كيف حال )?(?:الطقس|الجو)(?: اليوم| هلق| الان| الآن)?(?: ب| في| بال| عن| عند)? ?" + _PLACE + r"$"),
    re.compile(r"^(?:طقس|جو) " + _PLACE + r"$"),
]
_FORECAST = [re.compile(r"^(?:weather|forecast)(?: for)? this week(?: in| at| for)? " + _PLACE + r"$"), re.compile(r"^(?:طقس|الطقس|الجو) الاسبوع(?: القادم| الجاي)?(?: ب| في)? ?" + _PLACE + r"$"),re.compile(r"^(?:weather )?forecast(?: for| in)? " + _PLACE + r"$"), re.compile(r"^(?:توقعات الطقس|طقس الاسبوع|حالة الطقس للاسبوع)(?: للاسبوع)?(?: ب| في)? ?" + _PLACE + r"$")]
# batch 23 item 11: a trailing 'now' after the place no longer breaks the city capture.
_TIME = [re.compile(r"^(?:what(?:'s| is) the )?(?:current )?time(?: is it)?(?: right now)? (?:in|at) ([a-z ]{2,25}?)(?: now| right now)?$"), re.compile(r"^what time is it (?:in|at) ([a-z ]{2,25}?)(?: now| right now)?$"),
         re.compile(r"^(?:الساعه كم|كم الساعه|شو الوقت|الوقت الان|كم الوقت)(?: الان| هلق)?(?: في| ب)? ?([^\d\s]{2,20}(?: [^\d\s]{2,12})?)$")]
_FX = [
    re.compile(r"^(?:convert |how much is |what is |how many )?([\d,.]+) ?([a-z]{3}|[^\d\s]{2,12}(?: [^\d\s]{2,10})?) (?:to|in|into|الى|الي|ب|بال) ?([a-z]{3}|[^\d\s]{2,12}(?: [^\d\s]{2,10})?)$"),
    re.compile(r"^(?:كم )?(?:يساوي |سعر )?([\d,.]+) ?([^\d\s]{2,12}(?: [^\d\s]{2,10})?) (?:بال|ب|الى|الي) ?([^\d\s]{2,12}(?: [^\d\s]{2,10})?)$"),
]
_FX_BARE = re.compile(r"^(?:كم )?(?:سعر |بكم )?(الدولار|الدولار الامريكي|الدولار الأمريكي|اليورو)(?: اليوم| هلق| هلا)?$")
_FX_BARE_CODE = {"الدولار": "USD", "الدولار الامريكي": "USD", "الدولار الأمريكي": "USD", "اليورو": "EUR"}
# batch 23 item 15: the same bare rate question in English ('dollar rate today').
_FX_BARE_EN = re.compile(r"^(?:the )?(dollar|usd|euro|eur)(?: rate| price)?(?: today| now)?$")
_FX_BARE_EN_CODE = {"dollar": "USD", "usd": "USD", "euro": "EUR", "eur": "EUR"}
_FX_BARE_TARGET = "SYP"  # bare 'dollar rate' means vs the lira for the owner
_FX_PAIR = re.compile(r"^(?:price of |rate of )?([a-z]{3}) (?:to|in|into|vs|/) ([a-z]{3})(?: rate| today| now)?$")
_FX_BKAM = re.compile(r"^([\d,.]+)? ?([^\d\s]{2,12}) (?:بكم|بقديش|بقد ايش|كم) ([^\d\s]{2,12})$")
_CRYPTO = [re.compile(r"^(?:price of |what(?:'s| is) the price of |how much is )?(bitcoin|btc|ethereum|eth|solana|dogecoin|xrp|bnb|litecoin)(?: price| now| today)?(?: in usd)?$"),
           re.compile(r"^(?:سعر|كم سعر|بكم) ?(?:ال)?(بيتكوين|بتكوين|ايثيريوم|ايثريوم|سولانا|دوجكوين|ريبل|لايتكوين)(?: اليوم| الان| هلق)?$")]
_PRAYER = [re.compile(r"^(?:prayer|salah|namaz) times?(?: in| for)? ([a-z ]{2,30}),? ([a-z ]{2,30})$"),
           re.compile(r"^(?:مواقيت|اوقات|موعد) الصلاه(?: ب| في)? ?([^\d\s]{2,20})[ ،,]+([^\d\s]{2,20})$")]
_CITY_COUNTRY = {"دمشق": "Syria", "حلب": "Syria", "حمص": "Syria", "حماه": "Syria", "اللاذقيه": "Syria", "latakia": "Syria", "طرطوس": "Syria", "damascus": "Syria", "aleppo": "Syria", "homs": "Syria",
                 "بيروت": "Lebanon", "beirut": "Lebanon", "عمان": "Jordan", "amman": "Jordan", "القاهره": "Egypt", "cairo": "Egypt", "الرياض": "Saudi Arabia", "riyadh": "Saudi Arabia",
                 "مكه": "Saudi Arabia", "جده": "Saudi Arabia", "jeddah": "Saudi Arabia", "المدينه": "Saudi Arabia", "medina": "Saudi Arabia", "القدس": "Palestine", "jerusalem": "Palestine",
                 "الدوحه": "Qatar", "doha": "Qatar", "dubai": "UAE", "دبي": "UAE", "istanbul": "Turkey", "اسطنبول": "Turkey", "ankara": "Turkey", "انقره": "Turkey",
                 "بغداد": "Iraq", "baghdad": "Iraq", "london": "UK", "لندن": "UK", "berlin": "Germany", "برلين": "Germany", "paris": "France", "باريس": "France"}
# Default place when a weather/prayer/qibla/sun question names none (owner's home city;
# time.world already defaults to its timezone). One constant, drift-pinned by tests.
DEFAULT_CITY = "damascus"
DEFAULT_COUNTRY = _CITY_COUNTRY[DEFAULT_CITY]
_PRAYER_CITY = [re.compile(r"^(?:prayer|salah|namaz) times?(?: in| for)? ([a-z ]{2,30})$"), re.compile(r"^(?:مواقيت|اوقات|موعد|مواعيد) الصلاه(?: ب| في)? ?([^\d\s]{2,20})$"),
                 re.compile(r"^(?:وقت|موعد|متي|متي موعد|متي وقت) (?:صلاه |اذان )(?:الفجر|الظهر|العصر|المغرب|العشاء)(?: ب| في)? ?([^\d\s]{2,20})$"),
                 re.compile(r"^الصلاه(?: ب| في) ?([^\d\s]{2,20})$")]
_TEMP = [re.compile(r"^(?:what(?:'s| is) the )?temperature(?: now| today| right now)?(?: in| at| for)? " + _PLACE + r"$"), re.compile(r"^(?:درجه الحراره|الحراره)(?: اليوم| هلق| الان)?(?: ب| في| بال)? ?" + _PLACE + r"$")]
_SUN = [re.compile(r"^(?:what time is )?(?:the )?(sunrise|sunset)(?: time)?(?: today)?(?: in| at| for)? " + _PLACE + r"$"),
        re.compile(r"^(?:متي |وقت |شو وقت )?(?:ال)?(شروق|غروب|تشرق|تغرب)(?: الشمس)?(?: اليوم)?(?: ب| في)? ?" + _PLACE + r"$")]
_HOLIDAY = [re.compile(r"^(?:next |upcoming )?(?:public )?holidays?(?: in| for)? ([a-z ]{2,25})$"), re.compile(r"^(?:العطل|عطل|اجازات|العطلات)(?: الرسميه| القادمه)?(?: في| ب)? ?([^\d\s]{2,20})$")]
_WHO = [
    # batch 23 item 17: current-events topics (war, elections...) are excluded from
    # wiki in both languages - they go to web search, not a dictionary definition.
    re.compile(r"^(?:who (?:is|was|were)|what (?:is|are|was)|tell me about) (?!the time|the date|today|my |the (?:president|king|prime|capital|ceo|leader|population|currency|ruler|owner|founder|head)\b|the (?:war|elections?|world cup|earthquake|pandemic|ceasefire|floods?)\b|the price|price of|latest|news|your |it\b|this\b|that\b|going|the weather|the price|a good|the best|the capital|the biggest|the tallest)([a-z0-9' .-]{3,50})$"),
    re.compile(r"^(?:من هو|من هي|مين هو|مين هي|ما هو|ما هي|شو هو|شو هي|ما هي|عرفني على|حدثني عن)(?! (?:انا|انت|الوقت|التاريخ|اليوم|افضل|اكبر|اطول|اغني|سعر|اخبار|الطقس|الجو|رئيس|ملك|عاصمه|عملة|عمله|مؤسس)| (?:ال)?(?:حرب|حروب|انتخابات|مونديال|زلزال|زلازل|وبا|هدنه|ازمه)) ([^\d?؟]{2,40})$"),
]


_NEWS = [re.compile(r"^(?:latest |top |today's |the )?news(?: today)?(?: about| on| in| for| from)? ?([a-z0-9' .-]{0,40})$"), re.compile(r"^(?:what(?:'s| is) (?:the )?)?(?:latest|new) (?:news )?(?:about|on|in|from) ([a-z0-9' .-]{2,40})$"),
         re.compile(r"^what(?:'s| is) the news( today| now| right now|)$"),  # batch 23 item 12
         re.compile(r"^(?:اخر |آخر |احدث |شو |ايش )?(?:ال)?اخبار(?=\s|$)(?: اليوم| الان| هلق)?(?: عن| في| ب| حول)? ?([^\d?؟]{0,40})$")]
_TAIL = re.compile(r"\s+(?:today|now|right now|اليوم|هلق|الان|الآن)$")


_UNIT_WORDS = {
    "kilometers": "km", "kilometres": "km", "kilometer": "km", "kilometre": "km", "km": "km", "كم": "km", "كيلومتر": "km",
    "miles": "mi", "mile": "mi", "mi": "mi", "ميل": "mi", "ميلا": "mi",
    "meters": "m", "metres": "m", "meter": "m", "metre": "m", "m": "m", "متر": "m", "امتار": "m",
    "centimeters": "cm", "centimeter": "cm", "cm": "cm", "سم": "cm", "سنتيمتر": "cm",
    "feet": "ft", "foot": "ft", "ft": "ft", "قدم": "ft", "inches": "in", "inch": "in", "انش": "in", "بوصه": "in",
    "kg": "kg", "kilos": "kg", "kilo": "kg", "kilograms": "kg", "كيلو": "kg", "كغ": "kg", "كيلوغرام": "kg", "كجم": "kg",
    "pounds": "lb", "pound": "lb", "lbs": "lb", "lb": "lb", "باوند": "lb", "رطل": "lb",
    "grams": "g", "gram": "g", "غرام": "g", "جرام": "g", "ounces": "oz", "ounce": "oz", "oz": "oz",
    "liters": "l", "litres": "l", "liter": "l", "litre": "l", "لتر": "l", "gallons": "gal", "gallon": "gal", "غالون": "gal",
    "celsius": "c", "fahrenheit": "f", "kelvin": "k", "مئويه": "c", "فهرنهايت": "f",
    "c": "c", "f": "f", "k": "k", "mph": "mph", "km/h": "km/h", "kmh": "km/h",
}
def _uw(w: str) -> str | None:
    w = (w or "").strip()
    return _UNIT_WORDS.get(w) or (_UNIT_WORDS.get(w[2:]) if w.startswith("ال") else None)


_NUM = r"(-?\d+(?:[.,]\d+)?)"
_CONVERT = [
    re.compile(r"^(?:convert )?" + _NUM + r" ?([a-z/]{1,12}) (?:to|in|into) ([a-z/]{1,12})$"),
    re.compile(r"^(?:حول|كم يساوي|كم تساوي|كم|تحويل) ?" + _NUM + r" ?([^\d\s]{1,12}) (?:الى|ل|إلى|ب|الي) ?([^\d\s]{1,12})$"),
]
_PERCENT = [re.compile(r"^" + _NUM + r" ?% ?(?:of|from) " + _NUM + r"$"), re.compile(r"^" + _NUM + r" ?% ?من " + _NUM + r"$")]
_PERCENT_IS = re.compile(r"^(?:كم )?(?:نسب[هة]|بالمي[هة]|بالمئ[هة]) " + _NUM + r" (?:من|في) " + _NUM + r"$")
_PERCENT_IS_EN = re.compile(r"^" + _NUM + r" is what percent of " + _NUM + r"$")
_PERCENT_IS_EN2 = re.compile(r"^what percent of " + _NUM + r" is " + _NUM + r"$")
_MATH = re.compile(r"^(?:what(?:'s| is) |whats |كم يساوي |احسب |calc(?:ulate)? )?([\d\s.+\-*/x×÷^()%]{3,60})(?:=\??)?$")
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        a, b = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and (abs(b) > 100 or abs(a) > 1e6):
            raise ValueError("too large")
        return _OPS[type(node.op)](a, b)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    raise ValueError("unsupported")


_SPECIAL = [
    (re.compile(r"^(?:square root|sqrt)(?: of)? " + _NUM + r"$"), "sqrt"), (re.compile(r"^(?:جذر|الجذر التربيعي(?: ل| لل)?) ?" + _NUM + r"$"), "sqrt"),
    (re.compile(r"^(?:factorial(?: of)?|fact) " + _NUM + r"$"), "fact"), (re.compile(r"^(?:كم يساوي |احسب )?" + _NUM + r" ?(?:مضروب|!)$"), "fact"),
    (re.compile(r"^(?:what(?:'s| is) |calculate )?" + _NUM + r" (?:to the power(?: of)?|power) " + _NUM + r"$"), "pow"),
    (re.compile(r"^(?:what(?:'s| is) |calculate )?" + _NUM + r" squared$"), "sq"), (re.compile(r"^(?:what(?:'s| is) |calculate )?" + _NUM + r" cubed$"), "cube"),
    (re.compile(r"^(?:مربع|تربيع) " + _NUM + r"$"), "sq"), (re.compile(r"^(?:مكعب|تكعيب) " + _NUM + r"$"), "cube"), (re.compile(r"^" + _NUM + r" (?:اس|أس|اس ال) " + _NUM + r"$"), "pow"),
    (re.compile(r"^(?:what(?:'s| is) )?" + _NUM + r" ?(?:percent|per cent) of " + _NUM + r"$"), "pct"), (re.compile(r"^" + _NUM + r" ?بالمئه من " + _NUM + r"$"), "pct"),
]


def special_calc(kind: str, nums: tuple[str, ...]) -> str | None:
    import math

    try:
        a = float(nums[0].replace(",", "."))
        b = float(nums[1].replace(",", ".")) if len(nums) > 1 else 0.0
        fmt = answer_tools._fmt
        if kind == "sqrt":
            return f"sqrt({fmt(a)}) = {fmt(round(math.sqrt(a), 8))}" if a >= 0 else None
        if kind == "fact":
            return f"{int(a)}! = {math.factorial(int(a))}" if a == int(a) and 0 <= a <= 170 else None
        if kind == "pow":
            return f"{fmt(a)} ^ {fmt(b)} = {fmt(round(a ** b, 8))}" if abs(b) <= 100 and abs(a) <= 1e6 else None
        if kind in ("sq", "cube"):
            n = 2 if kind == "sq" else 3
            return f"{fmt(a)} ^ {n} = {fmt(round(a ** n, 8))}" if abs(a) <= 1e6 else None
        if kind == "pct":
            return f"{fmt(a)}% of {fmt(b)} = {fmt(round(a * b / 100, 6))}"
    except (ValueError, OverflowError):
        return None
    return None


def calc(expr: str) -> str | None:
    e = expr.replace("x", "*").replace("×", "*").replace("÷", "/").replace("^", "**").replace(" ", "")
    if not re.search(r"\d[+\-*/]+\(?-?\d", e) or "%" in e:
        return None
    try:
        v = _eval(ast.parse(e, mode="eval").body)
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, RecursionError):
        return None
    return f"{expr.strip()} = {answer_tools._fmt(round(v, 8))}"


_LEAD = {"حار", "حاره", "بارد", "بارده", "ممطر", "ممطره", "مشمس", "غائم", "رطب", "القادم", "القادمه", "الجاي", "الجايه", "this", "week", "next", "in"}


def _known_places() -> set[str]:
    from app import brain

    return set(_CITY_COUNTRY) | set(brain._TZ_NAMES)


def _place(v: str) -> str:
    words = _TAIL.sub("", v.strip()).strip().split()
    while len(words) > 1 and words[0] in _LEAD:
        words.pop(0)
    p = " ".join(words)
    if p and p[0] == "ب" and re.search(r"[\u0600-\u06FF]", p) and len(p) > 3 and p not in _known_places() and p[1:] in _known_places():
        p = p[1:]
    return p


def _city(v: str) -> str:
    v = v.strip(" ،,")
    known = _known_places()
    if v in known:
        return v
    return v[1:] if len(v) > 4 and v[0] == "ب" and re.search(r"[\u0600-\u06FF]", v) else v


def _first(pats: list[re.Pattern[str]], t: str) -> re.Match[str] | None:
    for p in pats:
        m = p.match(t)
        if m:
            return m
    return None


_DT = r"(\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{4})"
_WEEKDAY = [re.compile(r"^what day(?: of the week)? (?:is|was|will be) (?:it )?" + _DT + r"$"), re.compile(r"^what day (?:is|was|will be) (?:it )?(today|tomorrow|yesterday)$"), re.compile(r"^(اليوم|بكرا|غدا|امس|البارحه) شو يوم$"),
            re.compile(r"^(?:اي|ايش|شو) يوم (?:هو |كان |رح يكون )?(?:تاريخ )?" + _DT + r"$"), re.compile(r"^(?:اي|ايش|شو) يوم (اليوم|بكرا|غدا|امس|البارحه)$"),
            re.compile(r"^(?:ما هو |شو )?يوم " + _DT + r"$")]
_NOW_TIME = re.compile(r"^(?:what(?:'s| is) the time(?: now| right now)?|what time is it(?: now| right now)?|current time|time now|(?:كم|قديش|شو) (?:ال)?(?:ساعه|وقت)(?: الان| هلق| الحين)?|الساعه كم(?: الان| هلق)?|كم الوقت(?: الان| هلق)?)$")
_DAY_NOW = re.compile(r"^(?:what day is it|what day is today|which day is it|شو اليوم|ايش اليوم|اي يوم اليوم|اي يوم هو اليوم|شو يوم اليوم|ما هو اليوم)$")
_TODAY = re.compile(r"^(?:today(?:'s|s)? date|what(?:'s| is) (?:the )?(?:date|today's date)(?: today)?|what is today|(?:شو|ما هو|اي) تاريخ اليوم|التاريخ اليوم|تاريخ اليوم)$")
_UNTIL = [re.compile(r"^(?:how many days|how long)(?: are there)? (?:until|till|to|before) " + _DT + r"$"), re.compile(r"^days (?:until|till|to) " + _DT + r"$"),
          re.compile(r"^كم (?:يوم )?(?:باقي|بقي|يبقي|ضل|تبقي) (?:على|ل|الى|علي) " + _DT + r"$")]
_SYM = (("$", " usd "), ("€", " eur "), ("£", " gbp "))
_TOMORROW = re.compile(r"^(?:tomorrow(?: in)?|غدا|بكرا|بكره|باكر)(?: في| ب)? ?(.{2,40})$")
# batch 27: tomorrow-word questions with NO place were falling through to
# weather.now with the time word itself mangled into the place ('طقس بكرا' ->
# place 'كرا', 'weather tomorrow' -> place 'tomorrow'). Match them first.
_WEATHER_TOMORROW_BARE = re.compile(r"^(?:what(?:'s| is) the |how(?:'s| is) the )?weather(?: like)? tomorrow[?؟!.]*$")
_WEATHER_TOMORROW_BARE_AR = re.compile(r"^(?:كيف |شو )?(?:الطقس|الجو|طقس|جو) (?:غدا|بكرا|بكره|باكر)[?؟!.]*$")
_WEATHER_TOMORROW_FIRST_AR = re.compile(r"^(?:غدا|بكرا|بكره|باكر) (?:كيف |شو )?(?:الطقس|الجو|طقس|جو)[?؟!.]*$")
_WEATHER_AFTER_TOMORROW = re.compile(r"^(?:what(?:'s| is) the |how(?:'s| is) the )?weather(?: like)? (?:the day )?after tomorrow(?: (?:in|for) (.+))?[?؟!.]*$")
_WEATHER_AFTER_TOMORROW_AR = re.compile(r"^(?:كيف |شو )?(?:الطقس|الجو|طقس|جو) بعد (?:غدا|بكرا|بكره)[?؟!.]*$")
_RAIN_BARE = re.compile(r"^(?:will it rain|is it going to rain|is it raining) tomorrow[?؟!.]*$")
_RAIN_NOW_BARE = re.compile(r"^(?:is it raining|will it rain|is it going to rain)[?؟!.]*$")
_RAIN_BARE_AR = re.compile(r"^هل (?:ستمطر|راح تمطر|بتمطر|رح تمطر)(?: غدا| بكرا)?[?؟!.]*$")
_RAIN = [re.compile(r"^(?:will it rain|is it going to rain|is it raining)(?: tomorrow)?(?: in| at)? (?:tomorrow )?" + _PLACE + r"$"), re.compile(r"^هل (?:ستمطر|راح تمطر|بتمطر|رح تمطر)(?: غدا| بكرا)?(?: في| ب)? ?(?:غدا |بكرا )?" + _PLACE + r"$")]
_CUR_PAIR = [re.compile(r"^(?:price of |rate of |سعر |كم سعر |بكم )?(?:ال)?([a-z]{3,10}|[^\d\s]{2,10}) (?:to|in|vs|بال|ب|الى|الي|مقابل) ?(?:ال)?([a-z]{3,10}|[^\d\s]{2,10})$")]
_WEATHER_BARE = re.compile(r"^(?:weather|شو الطقس|كيف الطقس|الطقس|طقس|شو الجو|كيف الجو|الجو)$")
_PRAYER_BARE = re.compile(r"^(?:prayer times?|salah times?|مواقيت الصلاه|اوقات الصلاه|وقت الصلاه)$")
# batch 23 item 9: one named prayer + city ('فجر دمشق', 'صلاة الفجر دمشق').
_PRAYER_ONE = re.compile(r"^(?:صلاه |وقت صلاه )?(?:ال)?(فجر|صبح|ضحي|ظهر|عصر|مغرب|عشاء)(?: ب| في)? ?([^\d\s]{2,20})$")
_UNIT_RE = re.compile(r"^كم ([^\d\s]{1,12}) (?:في|ب) ?" + _NUM + r" ?([^\d\s]{1,12})$")
_UNIT_BKAM = re.compile(r"^([\d,.]+) ?([^\d\s]{1,12}) (?:كم|بكم|بقديش|بقد ايش|قديش) ?([^\d\s]{1,12})$")
_DIST_UNITS = {"km", "mi", "m", "ft", "in", "cm"}


_SMALL = {
    "salam": (("السلام عليكم", "سلام عليكم", "السلام عليكم ورحمه الله", "السلام عليكم ورحمه الله وبركاته"), "وعليكم السلام ورحمة الله، كيف فيني ساعدك؟"),
    "morning": (("صباح الخير", "صباح النور", "good morning", "morning"), None),
    "evening": (("مساء الخير", "مساء النور", "good evening", "good afternoon"), None),
    "hi": (("مرحبا", "مرحبتين", "اهلا", "اهلين", "هلا", "هلا والله", "هاي", "هلو", "hi", "hello", "hey", "hi there", "hello there"), None),
    "howru": (("كيف حالك", "كيفك", "شو اخبارك", "شلونك", "كيف الحال", "how are you", "how are you doing", "how r u", "whats up", "what's up", "sup"), None),
    "thanks": (("شكرا", "شكرا لك", "شكرا الك", "شكرا كتير", "شكرا جزيلا", "يعطيك العافيه", "يسلمو", "تسلم", "ممنونك", "ممنون", "thanks", "thank you", "thanks a lot", "thx", "ty"), None),
    "bye": (("مع السلامه", "الى اللقاء", "باي", "bye", "goodbye", "good night", "goodnight", "see you", "see ya", "تصبح على خير"), None),
    "ok": (("تمام", "اوكي", "ماشي", "كويس", "ok", "okay", "okey", "k"), None),
}
_SMALL_TEXT = {
    "morning": ("صباح النور، كيف فيني ساعدك؟", "Good morning, how can I help?"), "evening": ("مساء النور، كيف فيني ساعدك؟", "Good evening, how can I help?"),
    "hi": ("أهلا فيك، كيف فيني ساعدك؟", "Hi, how can I help?"), "thanks": ("على الرحب والسعة.", "You're welcome."),
    "bye": ("مع السلامة.", "Goodbye."), "howru": ("الحمد لله، تمام. كيف فيني ساعدك؟", "Doing well, thanks. How can I help?"),
    "ok": ("تمام.", "Okay."),
}


def smalltalk(text: str) -> str | None:
    """A short fixed reply to a bare greeting, thanks or goodbye (no model call). Anything longer than the phrase itself is left to the brain."""
    t = _norm(re.sub("[\u064b-\u0652\u0640]", "", text or ""))
    ar = bool(re.search(r"[\u0600-\u06FF]", t))
    for key, (phrases, fixed) in _SMALL.items():
        if t in {_norm(p) for p in phrases}:
            if fixed:
                return fixed
            return _SMALL_TEXT[key][0 if ar else 1]
    return None


def _is_cur(v: str) -> bool:
    c = live_tools.cur_code(v)
    return c in set(live_tools._CUR.values()) or (v.isascii() and len(v) == 3 and v.isalpha())


_MONTHS_AR = {"كانون الثاني": 1, "يناير": 1, "شباط": 2, "فبراير": 2, "اذار": 3, "مارس": 3, "نيسان": 4, "ابريل": 4, "ايار": 5, "مايو": 5, "حزيران": 6, "يونيو": 6, "تموز": 7, "يوليو": 7, "اب": 8, "اغسطس": 8, "ايلول": 9, "سبتمبر": 9, "تشرين الاول": 10, "اكتوبر": 10, "تشرين الثاني": 11, "نوفمبر": 11, "كانون الاول": 12, "ديسمبر": 12}
_MONTHS_EN = {n: i + 1 for i, n in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"])}
_DAYNAMES_EN = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_DAYNAMES_AR = ["الاثنين", "الثلاثاء", "الاربعاء", "الخميس", "الجمعه", "السبت", "الاحد"]
_WD_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
_MONTH_NAMES_AR = ["كانون الثاني", "شباط", "آذار", "نيسان", "أيار", "حزيران", "تموز", "آب", "أيلول", "تشرين الأول", "تشرين الثاني", "كانون الأول"]
_AR_RX = re.compile("[\u0600-\u06FF]")
_MISC = [
    ("year", re.compile(r"^(?:what year is it(?: now)?|current year|في اي (?:سنه|عام) نحن|شو السنه(?: الحالية| الحاليه)?|اي سنه(?: هي)? هلق)$")),
    ("month", re.compile(r"^(?:what month is it(?: now)?|current month|في اي شهر نحن|شو الشهر(?: الحالي)?|اي شهر هلق)$")),
    ("tomorrow", re.compile(r"^(?:what(?:'s| is) (?:the )?(?:date )?tomorrow(?:'s date)?|what(?:'s| is) tomorrow(?:'s)? date|tomorrow(?:'s)? date|(?:شو|ما هو) تاريخ (?:بكرا|بكره|غدا)|تاريخ (?:بكرا|بكره|غدا))$")),
    ("yesterday", re.compile(r"^(?:what(?:'s| is) (?:the )?(?:date )?yesterday|yesterday(?:'s)? date|(?:شو|ما هو) تاريخ (?:امس|البارحه)|تاريخ (?:امس|البارحه))$")),
    ("coin", re.compile(r"^(?:flip a coin|toss a coin|coin flip|اقلب عمله|ارمي عمله|اقلب قطعه|heads or tails)$")),
    ("dice", re.compile(r"^(?:roll (?:a )?(?:die|dice)|roll a d6|ارمي نرد|ارمي زهر|رمي النرد|اعطني رقم من 1 الى 6)$")),
]
_ISDAY = re.compile(r"^(?:is (?:it|today) (monday|tuesday|wednesday|thursday|friday|saturday|sunday)(?: today)?|هل اليوم (الاثنين|الثلاثاء|الاربعاء|الخميس|الجمعه|السبت|الاحد))$")
_DIM = re.compile(r"^(?:how many days (?:are )?in ([a-z]+)|كم يوم في (?:شهر )?([^\d?؟]{2,15}))$")


_DATE_TOK = r"(\d{4}-\d{2}-\d{2}|\d{1,2} [^\d\s]{3,12}|[a-z]{3,9} \d{1,2})"
_BETWEEN = [re.compile(r"^(?:how many days (?:are there )?between|days between) " + _DATE_TOK + r" (?:and|to) " + _DATE_TOK + r"$"),
            re.compile(r"^كم يوم بين " + _DATE_TOK + r" (?:و|الى|الي) ?" + _DATE_TOK + r"$")]
_AVG = re.compile(r"^(?:(?:what(?:'s| is) )?(?:the )?(?:average|mean) of|(?:كم )?(?:متوسط|معدل)) ?([\d.,]+(?:\s*(?:,|and|و)?\s*[\d.,]+)*)$")
_SPLIT = [re.compile(r"^split " + _NUM + r" (?:between|among|by) (\d{1,3})(?: people)?$"), re.compile(r"^(?:قسم|قسمه) " + _NUM + r" (?:على|علي|ع|بين) (\d{1,3})$")]
_TIP = [re.compile(r"^(?:what(?:'s| is) )?(?:a )?" + _NUM + r" ?% tip (?:on|of) " + _NUM + r"$"), re.compile(r"^tip " + _NUM + r" ?% (?:of|on) " + _NUM + r"$"), re.compile(r"^(?:بقشيش|اكراميه) " + _NUM + r" ?% (?:من|على|علي) " + _NUM + r"$")]
_SUN_NOPLACE = re.compile(r"^(?:when is |what time is |what(?:'s| is) )?(?:the )?(sunset|sunrise)(?: time)?(?: today)?$|^(?:متي |وقت |شو وقت )?(?:ال)?(غروب|شروق|تغرب|تشرق)(?: الشمس)?(?: اليوم)?$")


def _pdate(tok: str):
    from datetime import date, datetime
    yr = datetime.now().year
    tok = tok.strip()
    if re.match(r"\d{4}-", tok):
        return date.fromisoformat(tok)
    m = re.match(r"(\d{1,2}) (\S+)$", tok) or re.match(r"([a-z]+) (\d{1,2})$", tok)
    if not m:
        return None
    a, b = m.groups()
    day, mon = (int(a), b) if a.isdigit() else (int(b), a)
    mi = _MONTHS_EN.get(mon) or _MONTHS_AR.get(_fold_ar(mon)) or next((v for k, v in _MONTHS_EN.items() if k.startswith(mon) and len(mon) >= 3), None)
    return date(yr, mi, day) if mi else None


def _fold_ar(w: str) -> str:
    return w.translate(str.maketrans("أإآىة", "اايي" + "ه"))


def _between(a: str, b: str, ar: bool) -> str | None:
    try:
        d1, d2 = _pdate(a), _pdate(b)
    except ValueError:
        return None
    if not d1 or not d2:
        return None
    n = abs((d2 - d1).days)
    return f"{n} يوم بين {d1} و {d2}." if ar else f"{n} days between {d1} and {d2}."


_QIBLA_CITY = {"دمشق": "damascus", "حلب": "aleppo", "حمص": "homs", "اللاذقيه": "latakia", "بيروت": "beirut", "عمان": "amman", "القدس": "jerusalem",
               "بغداد": "baghdad", "القاهره": "cairo", "اسطنبول": "istanbul", "الرياض": "riyadh", "جده": "jeddah", "دبي": "dubai", "الدوحه": "doha", "المدينه": "medina"}
_QIBLA_RX = re.compile(r"^(?:qibla(?: direction)?|direction of (?:the )?qibla)(?: from| in)?(?: ([a-z ]{2,25}))?$|^(?:اتجاه )?القبله(?: (?:من|في|ب) ?([^\d\s]{2,20}))?$")
_ZAKAT_RX = re.compile(r"^zakat on " + _NUM + r"$|^(?:كم )?(?:ال)?زكا[هة] (?:على |علي |ل)?" + _NUM + r"$")
_MOON_RX = re.compile(r"^(?:moon phase(?: today)?|what(?:'s| is) the moon phase|قمر اليوم|شو قمر اليوم|طور القمر(?: الليله| اليوم)?|طور قمر(?: الليله| اليوم)?|حال[ته] القمر)$")
_STEPS_RX = re.compile(r"^" + _NUM + r" steps? (?:in|to|into) (?:km|kilometers?)$|^" + _NUM + r" km in steps$|^" + _NUM + r" خطو[هة] كم (?:كيلو|كيلومتر)$|^كم خطو[هة] ب ?" + _NUM + r" كيلو$")
# batch 23 item 10: 'باقي كم يوم عالعيد' word order (third alternative, its own group).
_EID_RX = re.compile(r"^(?:when is|how many days until|متى|متي|كم باقي علي|كم باقي على|كم بقي علي|شو موعد) (ramadan|eid(?: al[- ]?fitr)?|eid al[- ]?adha|arafah|ashura|mawlid|رمضان|عيد الفطر|عيد الاضحي|عيد الأضحى|عيد|العيد|عرفة|عرفه|عاشوراء|المولد)$|^(?:متى|متي|شو موعد) (العيد)$|^(?:باقي|بقي|ضل) كم يوم (?:على |علي |ع|ل)(العيد|عيد الفطر|عيد الاضحي|رمضان|عرفه|عاشوراء|المولد)$")
_HIJRI_TODAY_RX = re.compile(r"^(?:hijri date(?: today)?|what(?:'s| is) today(?:'s)? hijri date|التاريخ الهجري(?: اليوم)?|شو التاريخ الهجري|شو تاريخ اليوم بالهجري)$")
_EASTER_RX = re.compile(r"^(?:when is |متى |متي )?(?:easter|عيد الفصح|عيد القيام[هة])(?: (\d{4}))?$")
_PASSWORD_RX = re.compile(r"^(?:generate (?:me )?a password|give me a password|اعطني كلمه سر|كلمه سر قويه)$")
_DAYOFYEAR_RX = re.compile(r"^(?:day of year|what day of the year is it|اي يوم بالسنه|كم يوم بالسنه)$")
# batch 16 (items 364-381): routes for the b13 tools that had none. Patterns match _norm output:
# alef forms folded to ا, ta-marbuta to ه, Arabic-Indic digits already western.
_WATER_RX = re.compile(r"^(?:how much water should i drink|daily water intake) for " + _NUM + r" ?kg$|^i weigh " + _NUM + r" kg,? how much water$|^كم (?:لتر )?(?:مي|ماء) (?:لازم )?اشرب وزني " + _NUM + r"(?: كيلو)?$|^وزني " + _NUM + r" كيلو كم (?:لتر )?(?:مي|ماء) اشرب$")
_IDEALW_RX = re.compile(r"^ideal weight for " + _NUM + r" ?cm(?: (male|female))?$|^شو (?:هو )?وزني المثالي طولي " + _NUM + r"(?: سم)?$|^الوزن المثالي لطول " + _NUM + r"(?: سم)?$")
_BP_RX = re.compile(r"^(?:is )?" + _NUM + r" ?[ /] ?" + _NUM + r" (?:a )?(?:good |ok(?:ay)? )?(?:blood pressure|bp)$|^blood pressure " + _NUM + r" ?[ /] ?" + _NUM + r"$|^ضغطي " + _NUM + r" ?(?:/| علي ) ?" + _NUM + r"$")
_HR_RX = re.compile(r"^(?:heart rate zones|max heart rate) for " + _NUM + r"(?: years? old)?$|^نبضي المثالي (?:بالرياضه )?عمري " + _NUM + r"$")
_POMO_RX = re.compile(r"^pomodoro(?: plan)? for " + _NUM + r" (hours?|minutes?)$|^بدي اذاكر " + _NUM + r" ساعات? بومودورو$|^بومودورو " + _NUM + r" ساعات?$")
_WORDGOAL_RX = re.compile(r"^word goal " + _NUM + r" words in " + _NUM + r" days$|^بدي اكتب " + _NUM + r" كلمه ب ?" + _NUM + r" يوم$")
_ATTEND_RX = re.compile(r"^(?:i attended|attendance) " + _NUM + r" (?:of|out of) " + _NUM + r"(?: target " + _NUM + r")?$|^حاضر " + _NUM + r" من " + _NUM + r"(?: محاضره)?$")
_PAINT_RX = re.compile(r"^paint for (?:a )?" + _NUM + r" ?x ?" + _NUM + r"(?: ?x ?" + _NUM + r")? room$|^دهان لغرفه " + _NUM + r" (?:في|x) " + _NUM + r"$")
_PHONE_RX = re.compile(r"^(?:whose number is|who owns|check number) (\+?\d{6,15})$|^شو (?:شركه|شبكه) الرقم (\+?\d{6,15})$")
_CHEAPER_RX = re.compile(r"^(?:which is cheaper|cheaper):? " + _NUM + r" for " + _NUM + r" or " + _NUM + r" for " + _NUM + r"$|^اي ارخص " + _NUM + r" ب ?" + _NUM + r" ولا " + _NUM + r" ب ?" + _NUM + r"$")
_RULE3_RX = re.compile(r"^rule of three " + _NUM + r" " + _NUM + r" " + _NUM + r"$|^القاعده الثلاثيه " + _NUM + r" " + _NUM + r" " + _NUM + r"$")
_BUDGET_RX = re.compile(r"^split (?:my )?(?:salary|income) " + _NUM + r"$|^قسم راتبي " + _NUM + r"$|^قسم (?:مصروف|دخل) " + _NUM + r"$")
_TAFQIT_RX = re.compile(r"^" + _NUM + r" in arabic words$|^اكتب " + _NUM + r" (?:بالحروف|بالعربي)$|^تفقيط " + _NUM + r"$")
_DIGITS_RX = re.compile(r"^[\d٠-٩]+ in (english|western|arabic) digits$|^حول (?:ال)?ارقام [\d٠-٩]+ (لعربي|لانجليزي)$")
_TASHKEEL_RX = re.compile(r"^(?:remove tashkeel from|strip tashkeel)[: ] ?(.+)$|^شيل التشكيل (?:عن|من) (.+)$")
_NORMALIZE_AR_RX = re.compile(r"^normalize arabic[: ] ?(.+)$|^وحد (?:ال)?حروف (.+)$")
_FEELS_RX = re.compile(r"^feels like " + _NUM + r"(?: c)?(?: humidity " + _NUM + r")?(?: wind " + _NUM + r")?$|^شو الحراره المحسوسه " + _NUM + r"$|^الحراره المحسوسه " + _NUM + r"$")
_PERIOD_RX = re.compile(r"^(?:next period|period next)(?: last)? (\d{4}-\d{2}-\d{2})(?: cycle " + _NUM + r")?$|^دورتي اخرها (\d{4}-\d{2}-\d{2})(?: كل " + _NUM + r" يوم)?$")
_STEPS2_RX = re.compile(r"^how many steps is " + _NUM + r" km$|^" + _NUM + r" كيلو كم خطو[هة]$")
# batch 17 (items 389-413): routes for the 25 new b17 tools. Patterns match _norm output.
_PROTEIN_RX = re.compile(r"^protein for " + _NUM + r" ?kg(?: (sedentary|moderate|athlete))?$|^how much protein (?:should i (?:eat|have)|do i need) for " + _NUM + r" ?kg$|^كم بروتين بدي (?:بوزن )?" + _NUM + r"(?: كيلو)?$")
_CAFFEINE_RX = re.compile(r"^how much (?:coffee|caffeine) is (?:safe|too much)(?: for " + _NUM + r" ?kg)?$|^كم قهوه (?:مسموح|كثير) باليوم$")
_ONERM_RX = re.compile(r"^(?:1rm|one rep max) (?:of )?" + _NUM + r" ?x ?(\d+)$|^ماكس " + _NUM + r" ?x ?(\d+)$")
_PLATES_RX = re.compile(r"^plates for " + _NUM + r" ?kg(?: bar " + _NUM + r")?$")
_CGPA_RX = re.compile(r"^cgpa of ([\d .:]+)$|^معدلي التراكمي ([\d .:]+)$")
_ZODIAC_RX = re.compile(r"^(?:what(?:'s| is) my zodiac sign|zodiac sign)(?: for| on)? (\d{4}-\d{2}-\d{2})$|^شو برجي (\d{4}-\d{2}-\d{2})$|^شو برجي (\d{1,2})[-/](\d{1,2})$")
_CHINESE_RX = re.compile(r"^chinese zodiac (\d{4})$|^برجي الصيني (\d{4})$|^الابراج الصينيه (\d{4})$")
_LEAP_RX = re.compile(r"^is (\d{4}) a leap year$|^(\d{4}) سنه كبيسه$")
_FROMDOY_RX = re.compile(r"^day (\d{1,3}) of (\d{4})$|^اليوم (\d{1,3}) من سنه (\d{4})$")
_AGEDAYS_RX = re.compile(r"^age in days (?:born )?(\d{4}-\d{2}-\d{2})$|^عمري بالايام (\d{4}-\d{2}-\d{2})$|^عمري بالايام (\d{1,2})[-/](\d{1,2})[-/](\d{4})$")
_TIP_RX = re.compile(r"^tip " + _NUM + r" ?%? on " + _NUM + r"(?: for " + _NUM + r")?$|^اكراميه " + _NUM + r" ?%? من " + _NUM + r"(?: ل ?" + _NUM + r")?$")
_DENOM_RX = re.compile(r"^break ?down " + _NUM + r" (?:syp|lira|pounds?)$|^صرف " + _NUM + r" ليره$|^صرّف " + _NUM + r" ليره$")
_OVERTIME_RX = re.compile(r"^overtime " + _NUM + r" ?h(?:ours?)? on salary " + _NUM + r"(?: at " + _NUM + r" ?x)?$|^اضافي " + _NUM + r" ساعات? وراتبي " + _NUM + r"$")
_DATAPLAN_RX = re.compile(r"^" + _NUM + r" gb (?:left )?for " + _NUM + r" days$|^عندي " + _NUM + r" جيجا وباقي " + _NUM + r" (?:ايام|يوم)$")
_ROT13_RX = re.compile(r"^rot13[: ] ?(.+)$")
_REVERSE_RX = re.compile(r"^reverse[: ] ?(.+)$|^اعكس (?:كلمه )?(.+)$")
_PALINDROME_RX = re.compile(r"^is (.+) a palindrome$|^هل كلمه (.+) متناظره$")
_EPOCH_RX = re.compile(r"^epoch (\d{6,12})$|^epoch of (\d{4}-\d{2}-\d{2}(?: \d{2}:\d{2})?)$")
_CRON_RX = re.compile(r"^explain cron (.+)$|^شو يعني cron (.+)$")
_URLPARSE_RX = re.compile(r"^parse url (\S+)$|^حلل (?:ال)?رابط (\S+)$")
_TILES_RX = re.compile(r"^tiles for (?:a )?" + _NUM + r" ?x ?" + _NUM + r" m(?: tile " + _NUM + r")?$|^بلاط لغرفه " + _NUM + r" (?:في|x) " + _NUM + r"(?: بلاطه " + _NUM + r")?$")
_RECIPE_RX = re.compile(r"^scale recipe (.+) x ?" + _NUM + r"$|^كبر الوصفه (.+) x ?" + _NUM + r"$")
_SIZE_RX = re.compile(r"^size " + _NUM + r" ?eu in (us|uk)$|^(xs|s|m|l|xl|xxl|3xl) shirt in eu$|^مقاسي " + _NUM + r" اوروبي شو بالامريكي$")
_DICE_RX = re.compile(r"^roll (\d{1,2}d\d{1,3})$|^ارمي (\d{1,2}d\d{1,3})$")
_CONTRAST_RX = re.compile(r"^contrast (#[0-9a-f]{6}) (?:and |vs )?(#[0-9a-f]{6})$")
# batch 21 tools (round 3): home electricity, kitchen, sport, fun, text, color/screen, math, money.
_WATT_RX = re.compile(r"^amps for " + _NUM + r" ?w(?:atts)?(?: at " + _NUM + r" ?v)?$|^watts for " + _NUM + r" ?a(?:mps)?(?: at " + _NUM + r" ?v)?$|^كم امبير " + _NUM + r" واط$")
_BATTERY_RX = re.compile(r"^backup " + _NUM + r" ?wh load " + _NUM + r" ?w$|^بطاريه " + _NUM + r" واط ساعه وحمل " + _NUM + r" واط$")
_SOLAR_RX = re.compile(r"^solar for " + _NUM + r" ?wh(?: per)? day(?: sun " + _NUM + r" ?h)?$|^الواح لـ " + _NUM + r" واط ساعه باليوم$")
_BTU_RX = re.compile(r"^ac (?:btu )?for " + _NUM + r" ?m2$|^مكيف لغرفه " + _NUM + r" متر$")
_COFFEE_RX = re.compile(r"^coffee " + _NUM + r" ?g(?: ratio " + _NUM + r")?$|^قهوه " + _NUM + r" غرام$")
_DOUGH_RX = re.compile(r"^dough " + _NUM + r" ?g flour(?: " + _NUM + r" ?%)?$|^عجينه " + _NUM + r" غرام طحين$")
_YEAST_RX = re.compile(r"^yeast " + _NUM + r" ?g (instant|dry|fresh)$|^خميره " + _NUM + r" غرام (فوريه|ناشفه|طازجه)$")
_OVEN_RX = re.compile(r"^oven " + _NUM + r" ?(c|f|gas)$|^oven gas " + _NUM + r"$|^فرن " + _NUM + r" ?(مئويه|فهرنهايت)$")
_RICE_RX = re.compile(r"^rice " + _NUM + r" cups?( white| brown)?$|^رز " + _NUM + r" كاسات( ابيض| اسمر)?$")
_RACE_RX = re.compile(r"^predict " + _NUM + r" ?km from " + _NUM + r" ?km in " + _NUM + r" ?min$")
_ELO_RX = re.compile(r"^elo " + _NUM + r" vs " + _NUM + r" (win|draw|loss)$")
_NOTE_RX = re.compile(r"^note ([a-g]#?[0-8]|[a-g]b[0-8])$", re.I)
_PETAGE_RX = re.compile(r"^(dog|cat) age " + _NUM + r"$|^عمر (كلب|قط) " + _NUM + r"$")
_PLANETS_RX = re.compile(r"^age " + _NUM + r" on planets$|^عمري " + _NUM + r" علي الكواكب$")
_SPELL_RX = re.compile(r"^spell ([a-z ]{1,40})$", re.I)
_CAESAR_RX = re.compile(r"^caesar " + _NUM + r"[: ] ?(.+)$", re.I)
_BINARY_RX = re.compile(r"^binary[: ] ?(.+)$", re.I)
_MIX_RX = re.compile(r"^mix (#[0-9a-f]{6}) (?:and |with )?(#[0-9a-f]{6})$", re.I)
_PPI_RX = re.compile(r"^ppi " + _NUM + r" ?x ?" + _NUM + r" at " + _NUM + r" ?in$")
_ASPECT_RX = re.compile(r"^ratio " + _NUM + r" ?x ?" + _NUM + r"(?: width " + _NUM + r")?$")
_FRACTION_RX = re.compile(r"^simplify " + _NUM + r"/" + _NUM + r"$|^بسط " + _NUM + r"/" + _NUM + r"$")
_AMORT_RX = re.compile(r"^amortize " + _NUM + r" at " + _NUM + r" ?% for " + _NUM + r" months$")
_RING_RX = re.compile(r"^ring size " + _NUM + r" ?mm$|^مقاس خاتم " + _NUM + r" ملم$")
_TV_RX = re.compile(r"^tv distance " + _NUM + r" ?in$|^مسافه تلفزيون " + _NUM + r" انش$")
_LETTER_RX = re.compile(r"^grade " + _NUM + r" ?%$", re.I)
# batch 25 tools (round 4): home electricity/water, construction, kitchen, media, music, reference, money.
_DATE_S = r"([0-9]{1,4}[/\-.][0-9]{1,2}[/\-.][0-9]{1,4})"
_PREG_RX = re.compile(r"^pregnant since " + _DATE_S + r"$|^حامل من " + _DATE_S + r"$")
_GOLD_RX = re.compile(r"^gold (\d{1,2})k(?: at " + _NUM + r")?$|^دهب عيار (\d{1,2})(?: بسعر " + _NUM + r")?$")
_GEN_RX = re.compile(r"^generator " + _NUM + r" ?l(?:iters?)? load " + _NUM + r" ?w$|^مولده " + _NUM + r" ليتر وحمل " + _NUM + r" واط$")
_LOAD_RX = re.compile(r"^load ([\d, ]+?) ?w(?:atts)?(?: capacity " + _NUM + r" ?w)?$|^حمل ([\d, ]+?) واط(?: ومصدر " + _NUM + r" واط)?$")
_HEATER_RX = re.compile(r"^heater for " + _NUM + r" ?m2$|^دفايه لغرفه " + _NUM + r" متر$")
_TANK_RX = re.compile(r"^tank " + _NUM + r" ?x ?" + _NUM + r" ?x ?" + _NUM + r" ?cm$|^fill " + _NUM + r" ?l at " + _NUM + r" ?lpm$|^خزان " + _NUM + r" في " + _NUM + r" في " + _NUM + r" سم$")
_CONCRETE_RX = re.compile(r"^concrete " + _NUM + r" ?m3$|^بيتون " + _NUM + r" متر مكعب$")
_BLOCKS_RX = re.compile(r"^blocks for " + _NUM + r" ?m2$|^بلوك لجدار " + _NUM + r" متر$")
_PAYBACK_RX = re.compile(r"^solar payback " + _NUM + r" cost " + _NUM + r" ?kwh at " + _NUM + r"$|^رد راس مال شمسي " + _NUM + r" توفير " + _NUM + r" كيلواط بـ ?" + _NUM + r"$")
_CHARGE_RX = re.compile(r"^charge " + _NUM + r" ?ah at " + _NUM + r" ?a$|^شحن بطاريه " + _NUM + r" امبير ساعه بـ ?" + _NUM + r" امبير$")
_OVERLAP_RX = re.compile(r"^meeting overlap utc ?" + _NUM + r" utc ?" + _NUM + r"$|^اجتماع بين utc ?" + _NUM + r" و ?utc ?" + _NUM + r"$")
_QUARTER_RX = re.compile(r"^quarter of " + _DATE_S + r"$|^اي ربع " + _DATE_S + r"$")
_CRONNEXT_RX = re.compile(r"^cron next (.+)$|^مواعيد كرون (.+)$")
_QURAN_RX = re.compile(r"^quran by " + _DATE_S + r"$|^ختم القران قبل " + _DATE_S + r"$")
_PETFOOD_RX = re.compile(r"^(dog|cat) food " + _NUM + r" ?kg$|^اكل (كلب|قط) " + _NUM + r" كيلو$")
_DONENESS_RX = re.compile(r"^doneness (chicken|beef|steak|lamb|fish|pork|mince|kebab)$|^استواء (دجاج|لحم بقر|ستيك|خروف|سمك|لحم خنزير|لحم مفروم|كباب)$")
_PAN_RX = re.compile(r"^pan " + _NUM + r" ?cm (round|square)$|^صينيه " + _NUM + r" سم (دائريه|مربعه)$")
_PASTA_RX = re.compile(r"^pasta " + _NUM + r" ?g$|^معكرونه " + _NUM + r" غرام$")
_SOURDOUGH_RX = re.compile(r"^sourdough feed " + _NUM + r" ?g(?: ratio " + _NUM + r")?$|^خميره بلديه " + _NUM + r" غرام$")
_VIDEO_RX = re.compile(r"^video " + _NUM + r" ?min at " + _NUM + r" ?mbps$|^فيديو " + _NUM + r" دقيقه بـ ?" + _NUM + r" ميغا$")
_PRINT_RX = re.compile(r"^print " + _NUM + r" ?x ?" + _NUM + r" ?px(?: at " + _NUM + r" ?dpi)?$|^طباعه " + _NUM + r" في " + _NUM + r" بكسل$")
_BPM_RX = re.compile(r"^delay at " + _NUM + r" ?bpm$|^ديلاي " + _NUM + r" bpm$", re.I)
_DICEP_RX = re.compile(r"^chance (\d{1,2}d\d{1,3}) at least (\d+)$|^احتمال (\d{1,2}d\d{1,3}) علي الاقل (\d+)$")
_DIAL_RX = re.compile(r"^calling code for ([a-z ]{2,25})$|^رمز (?:نداء|اتصال) ([^\d\s]{2,20}(?: [^\d\s]{2,15})?)$")
_QUIT_RX = re.compile(r"^quit savings " + _NUM + r" per day since " + _DATE_S + r"$|^توفير الاقلاع " + _NUM + r" يوميا من " + _DATE_S + r"$")
# b13 tools reachable from quick_answers (item 387 ledger; MODEL_ONLY says why the rest have no route).
ROUTED_B13 = ("steps.convert", "eid.countdown", "hijri.today", "easter.date", "password.gen", "date.dayofyear",
              "water.intake", "ideal.weight", "bp.category", "heart.zones", "pomodoro.plan", "word.goal",
              "attendance.calc", "paint.calc", "phone.info", "unit.price", "rule.three", "budget.split",
              "number.words_ar", "digit.convert", "feels.like", "period.next", "arabic.strip_tashkeel", "arabic.normalize")
MODEL_ONLY_B13 = {"bodyfat.navy": "needs 4-5 body measurements, not a one-line question"}


_NAMED_DAYS = {"christmas": (12, 25, "Christmas"), "الميلاد": (12, 25, "عيد الميلاد"), "عيد الميلاد": (12, 25, "عيد الميلاد"), "new year": (1, 1, "New Year"), "new years": (1, 1, "New Year"), "new year's": (1, 1, "New Year"),
               "راس السنه": (1, 1, "رأس السنة"), "رأس السنه": (1, 1, "رأس السنة"), "السنه الجديده": (1, 1, "رأس السنة")}
_COUNTDOWN = [re.compile(r"^(?:how many days|how long)(?: are there)? (?:until|till|to|before) (?:the )?(christmas|new year(?:'s|s)?)(?: day| eve)?$"),
              re.compile(r"^كم (?:يوم )?(?:باقي|بقي|ضل|تبقي) (?:على|علي|ل|الى) (?:ال)?(عيد الميلاد|الميلاد|راس السنه|رأس السنه|السنه الجديده)$")]
_NEXT_WD = [re.compile(r"^(?:how long|how many days)(?: is it)? (?:until|till|to|before) (?:next )?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)$"),
            re.compile(r"^كم (?:يوم )?(?:باقي|بقي|ضل|تبقي) (?:على|علي|ل|الى) (?:يوم )?(الاثنين|الثلاثاء|الاربعاء|الخميس|الجمعه|السبت|الاحد)$")]
_AGE = [re.compile(r"^(?:how old am i|what(?:'s| is) my age) if i (?:was )?born in (\d{4})$"), re.compile(r"^how old am i if born in (\d{4})$"), re.compile(r"^كم عمري (?:اذا|لو|اذا انا) (?:ولدت|انا مولود|مولود) (?:في |بسنه |سنه )?(\d{4})$")]
_BMI = re.compile(r"^bmi (\d{2,3}(?:\.\d)?) ?kg (\d{2,3}) ?cm$")
_TEMP_AR = re.compile(r"^" + _NUM + r" درجه (مئويه|فهرنهايت) (?:بال|الى|الي|ب)(مئويه|فهرنهايت|مئوي|فهرنهايتي)$")
_DUR = {"second": 1, "seconds": 1, "ثانيه": 1, "ثواني": 1, "minute": 60, "minutes": 60, "دقيقه": 60, "دقايق": 60, "دقائق": 60, "hour": 3600, "hours": 3600, "ساعه": 3600, "ساعات": 3600,
        "day": 86400, "days": 86400, "يوم": 86400, "ايام": 86400, "week": 604800, "weeks": 604800, "اسبوع": 604800, "اسابيع": 604800, "year": 31536000, "years": 31536000, "سنه": 31536000, "سنوات": 31536000}
_DUR_Q = [re.compile(r"^how many (\w+) (?:are )?in (?:a |an |one |1 )?(\w+)$"), re.compile(r"^كم (\S+) (?:في|ب) (?:ال)?(\S+)$")]
_BIGGER = {"second": "seconds", "minute": "minutes", "hour": "hours", "day": "days", "week": "weeks", "year": "years", "ثانيه": "ثانيه", "دقيقه": "دقيقه", "ساعه": "ساعه", "يوم": "يوم", "اسبوع": "اسبوع", "سنه": "سنه"}


def _quick_extra(t: str) -> tuple[str, dict] | None:
    from datetime import date, datetime
    from zoneinfo import ZoneInfo
    ar = bool(_AR_RX.search(t))
    today = datetime.now(ZoneInfo("Asia/Damascus")).date()
    for rx in _COUNTDOWN:
        if m := rx.match(t):
            key = m.group(1).replace("'s", "s")
            mo, dd, label = _NAMED_DAYS.get(key) or _NAMED_DAYS.get(key.rstrip("s")) or (None, None, None)
            if mo:
                d = date(today.year, mo, dd)
                if d < today:
                    d = date(today.year + 1, mo, dd)
                n = (d - today).days
                return "misc.quick", {"kind": "text", "arg": (f"باقي {n} يوم على {label} ({d})." if ar else f"{n} days until {label} ({d}).")}
    for rx in _NEXT_WD:
        if m := rx.match(t):
            names = _DAYNAMES_EN if m.group(1) in _DAYNAMES_EN else _DAYNAMES_AR
            n = (names.index(m.group(1)) - today.weekday()) % 7
            if ar:
                nm = _WD_AR[_DAYNAMES_AR.index(m.group(1))]
                return "misc.quick", {"kind": "text", "arg": f"اليوم هو {nm}." if n == 0 else f"باقي {n} يوم على {nm}."}
            return "misc.quick", {"kind": "text", "arg": f"Today is {m.group(1).title()}." if n == 0 else f"{n} day{'s' if n != 1 else ''} until {m.group(1).title()}."}
    for rx in _AGE:
        if m := rx.match(t):
            y = int(m.group(1))
            if 1900 <= y <= today.year:
                a = today.year - y
                return "misc.quick", {"kind": "text", "arg": (f"عمرك {a - 1} أو {a} حسب يوم ميلادك." if ar else f"You are {a - 1} or {a}, depending on your birthday.")}
    if m := _BMI.match(t):
        kg, cm = float(m.group(1)), float(m.group(2))
        if 100 <= cm <= 250 and 20 <= kg <= 400:
            b = kg / (cm / 100) ** 2
            cat = "underweight" if b < 18.5 else "normal" if b < 25 else "overweight" if b < 30 else "obese"
            return "misc.quick", {"kind": "text", "arg": f"BMI {b:.1f} ({cat}, WHO ranges)."}
    if m := _TEMP_AR.match(t):
        a = {"مئويه": "c", "مئوي": "c", "فهرنهايت": "f", "فهرنهايتي": "f"}
        f, to = a[m.group(2)], a[m.group(3)]
        if f != to:
            return "unit.convert", {"value": m.group(1), "from": f, "to": to}
    for rx in _DUR_Q:
        if m := rx.match(t):
            small, big = m.group(1), m.group(2)
            small_k = small if small in _DUR else small.rstrip("s")
            if small_k in _DUR and big in _DUR and _DUR[small_k] < _DUR[big]:
                n = _DUR[big] // _DUR[small_k]
                return "misc.quick", {"kind": "text", "arg": (f"{n:,} {small} in 1 {big}" if not ar else f"{n:,} {small} في {big}")}
            sk, bk = _uw(small), _uw(big)
            if sk and bk and sk != bk and not ar:
                return "unit.convert", {"value": "1", "from": bk, "to": sk}
    return None


def _misc(kind: str, arg: str = "", ar: bool = False) -> str:
    import calendar
    import random
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo("Asia/Damascus"))
    if kind == "text":
        return arg
    if kind == "year":
        return f"{now.year}"
    if kind == "month":
        return f"{_MONTH_NAMES_AR[now.month - 1]} {now.year}" if ar else f"{now:%B %Y}"
    if kind in ("tomorrow", "yesterday"):
        d = now + timedelta(days=1 if kind == "tomorrow" else -1)
        return f"{d:%Y-%m-%d} ({_WD_AR[d.weekday()] if ar else d.strftime('%A')})"
    if kind == "coin":
        return random.choice(["صورة", "كتابة"] if ar else ["Heads", "Tails"])
    if kind == "dice":
        return str(random.randint(1, 6))
    if kind == "isday":
        want = arg if arg in _DAYNAMES_EN else _DAYNAMES_EN[_DAYNAMES_AR.index(arg)]
        real = _DAYNAMES_EN[now.weekday()]
        if ar:
            return ("نعم، " if want == real else "لا، ") + f"اليوم {_WD_AR[now.weekday()]}."
        return f"Yes, today is {real.title()}." if want == real else f"No, today is {real.title()}."
    if kind == "dim":
        m = _MONTHS_EN.get(arg) or _MONTHS_AR.get(arg)
        if not m:
            return ""
        n = calendar.monthrange(now.year, m)[1]
        return f"{_MONTH_NAMES_AR[m - 1]} {now.year} فيه {n} يوم." if ar else f"{calendar.month_name[m]} {now.year} has {n} days."
    return ""


def route(text: str) -> tuple[str, dict] | None:
    """The live tool and arguments a message clearly asks for, or None."""
    t = _norm(text)
    if not t or len(t) > 90:
        return None
    for sym, word in _SYM:
        if sym in t:
            t = re.sub(r"\s+", " ", t.replace(sym, word)).strip()
    if m := _first(_WEEKDAY, t):
        w = {"اليوم": "today", "بكرا": "tomorrow", "غدا": "tomorrow", "امس": "yesterday", "البارحه": "yesterday"}
        return "date.weekday", {"date": w.get(m.group(1), m.group(1))}
    if _TODAY.match(t):
        return "date.weekday", {"date": "today"}
    if x := _quick_extra(t):
        return x
    if fid := self_knowledge.match(t):
        return "self.fact", {"fact": fid, "ar": bool(_AR_RX.search(t))}
    if m := _QIBLA_RX.match(t):
        raw = (m.group(1) or m.group(2) or "").strip()
        city = _QIBLA_CITY.get(raw, raw) if raw and raw != "direction" else DEFAULT_CITY
        return "qibla.direction", {"city": city}
    if m := _ZAKAT_RX.match(t):
        return "zakat.calc", {"wealth": (m.group(1) or m.group(2)).replace(",", "")}
    if m := _STEPS_RX.match(t):
        g = m.groups()
        if g[0] or g[2]:
            return "steps.convert", {"steps": (g[0] or g[2]).replace(",", "")}
        return "steps.convert", {"km": (g[1] or g[3]).replace(",", "")}
    if m := _EID_RX.match(t):
        ev = (m.group(1) or m.group(2) or m.group(3) or "").strip()  # batch 23 item 10: third alternative owns group 3
        return "eid.countdown", {"event": "" if ev in ("عيد", "العيد") else ev}
    if _HIJRI_TODAY_RX.match(t):
        return "hijri.today", {}
    if m := _EASTER_RX.match(t):
        return "easter.date", {"year": m.group(1) or ""}
    if _PASSWORD_RX.match(t):
        return "password.gen", {}
    if _DAYOFYEAR_RX.match(t):
        return "date.dayofyear", {}
    if m := _WATER_RX.match(t):
        return "water.intake", {"weight_kg": next(g for g in m.groups() if g)}
    if m := _IDEALW_RX.match(t):
        g = m.groups()
        height = g[0] or g[2] or g[3]
        return "ideal.weight", {"height_cm": height, "sex": g[1] or "male"}
    if m := _BP_RX.match(t):
        nums = [g for g in m.groups() if g]
        return "bp.category", {"systolic": nums[0], "diastolic": nums[1]}
    if m := _HR_RX.match(t):
        return "heart.zones", {"age": next(g for g in m.groups() if g)}
    if m := _POMO_RX.match(t):
        g = [x for x in m.groups() if x]
        minutes = g[0] if (len(g) > 1 and g[1].startswith("minute")) else str(float(g[0]) * 60) if len(g) > 1 else str(float(g[0]) * 60)
        return "pomodoro.plan", {"minutes": minutes}
    if m := _WORDGOAL_RX.match(t):
        nums = [g for g in m.groups() if g]
        return "word.goal", {"total_words": nums[0], "days": nums[1]}
    if m := _ATTEND_RX.match(t):
        nums = [g for g in m.groups() if g]
        args = {"attended": nums[0], "total": nums[1]}
        if len(nums) > 2:
            args["target_percent"] = nums[2]
        return "attendance.calc", args
    if m := _PAINT_RX.match(t):
        nums = [g for g in m.groups() if g]
        args = {"length_m": nums[0], "width_m": nums[1]}
        if len(nums) > 2:
            args["height_m"] = nums[2]
        return "paint.calc", args
    if m := _PHONE_RX.match(t):
        return "phone.info", {"number": m.group(1) or m.group(2)}
    if m := _CHEAPER_RX.match(t):
        nums = [g for g in m.groups() if g]
        return "unit.price", {"qty1": nums[0], "price1": nums[1], "qty2": nums[2], "price2": nums[3]}
    if m := _RULE3_RX.match(t):
        nums = [g for g in m.groups() if g]
        return "rule.three", {"a": nums[0], "b": nums[1], "c": nums[2]}
    if m := _BUDGET_RX.match(t):
        return "budget.split", {"income": next(g for g in m.groups() if g)}
    if m := _TAFQIT_RX.match(t):
        return "number.words_ar", {"n": next(g for g in m.groups() if g)}
    if m := _DIGITS_RX.match(t):
        to = m.group(1) or m.group(2)
        digits = re.search(r"[\d٠-٩]+", text)
        return "digit.convert", {"text": digits.group(0) if digits else "", "to": "arabic" if to in ("arabic", "لعربي") else "western"}
    if m := _TASHKEEL_RX.match(t):
        return "arabic.strip_tashkeel", {"text": m.group(1) or m.group(2)}
    if m := _NORMALIZE_AR_RX.match(t):
        return "arabic.normalize", {"text": m.group(1) or m.group(2)}
    if m := _FEELS_RX.match(t):
        nums = [g for g in m.groups() if g]
        args = {"temp_c": nums[0]}
        if len(nums) > 1 and "humidity" in t:
            args["humidity_percent"] = nums[1]
        if len(nums) > 2:
            args["wind_kmh"] = nums[2]
        return "feels.like", args
    if m := _PERIOD_RX.match(t):
        g = [x for x in m.groups() if x]
        args = {"last": g[0]}
        if len(g) > 1:
            args["cycle_days"] = g[1]
        return "period.next", args
    if m := _STEPS2_RX.match(t):
        return "steps.convert", {"km": next(g for g in m.groups() if g)}
    # batch 17 routes (items 389-413)
    if m := _PROTEIN_RX.match(t):
        nums = [g for g in m.groups() if g]
        args = {"weight_kg": nums[0]}
        if len(nums) > 1 and nums[1] in ("sedentary", "moderate", "athlete"):
            args["activity"] = nums[1]
        return "protein.goal", args
    if m := _CAFFEINE_RX.match(t):
        nums = [g for g in m.groups() if g]
        return "caffeine.limit", ({"weight_kg": nums[0]} if nums else {})
    if m := _ONERM_RX.match(t):
        nums = [g for g in m.groups() if g]
        return "onerm.calc", {"weight": nums[0], "reps": nums[1]}
    if m := _PLATES_RX.match(t):
        nums = [g for g in m.groups() if g]
        args = {"target": nums[0]}
        if len(nums) > 1:
            args["bar"] = nums[1]
        return "plate.loading", args
    if m := _CGPA_RX.match(t):
        return "cgpa.calc", {"pairs": m.group(1) or m.group(2)}
    if m := _ZODIAC_RX.match(t):
        g = m.groups()
        if g[0] or g[1]:
            return "zodiac.sign", {"date": g[0] or g[1]}
        return "zodiac.sign", {"date": f"2000-{int(g[3]):02d}-{int(g[2]):02d}"}
    if m := _CHINESE_RX.match(t):
        return "chinese.zodiac", {"year": next(g for g in m.groups() if g)}
    if m := _LEAP_RX.match(t):
        return "leap.year", {"year": next(g for g in m.groups() if g)}
    if m := _FROMDOY_RX.match(t):
        nums = [g for g in m.groups() if g]
        return "date.from_dayofyear", {"day": nums[0], "year": nums[1]}
    if m := _AGEDAYS_RX.match(t):
        g = m.groups()
        if g[0] or g[1]:
            return "age.days", {"birthdate": g[0] or g[1]}
        return "age.days", {"birthdate": f"{g[4]}-{int(g[3]):02d}-{int(g[2]):02d}"}
    if m := _TIP_RX.match(t):
        nums = [g for g in m.groups() if g]
        args = {"percent": nums[0], "bill": nums[1]}
        if len(nums) > 2:
            args["people"] = nums[2]
        return "tip.calc", args
    if m := _DENOM_RX.match(t):
        return "currency.denominations", {"amount": next(g for g in m.groups() if g)}
    if m := _OVERTIME_RX.match(t):
        nums = [g for g in m.groups() if g]
        args = {"hours": nums[0], "salary": nums[1]}
        if len(nums) > 2:
            args["multiplier"] = nums[2]
        return "overtime.pay", args
    if m := _DATAPLAN_RX.match(t):
        nums = [g for g in m.groups() if g]
        return "data.plan", {"gb": nums[0], "days": nums[1]}
    if m := _ROT13_RX.match(t):
        return "text.rot13", {"text": m.group(1)}
    if m := _REVERSE_RX.match(t):
        return "text.reverse", {"text": m.group(1) or m.group(2)}
    if m := _PALINDROME_RX.match(t):
        return "text.palindrome", {"text": m.group(1) or m.group(2)}
    if m := _EPOCH_RX.match(t):
        return "epoch.convert", {"value": m.group(1) or m.group(2)}
    if m := _CRON_RX.match(t):
        return "cron.explain", {"expr": m.group(1) or m.group(2)}
    if m := _URLPARSE_RX.match(t):
        return "url.parse", {"url": m.group(1) or m.group(2)}
    if m := _TILES_RX.match(t):
        nums = [g for g in m.groups() if g]
        args = {"length_m": nums[0], "width_m": nums[1]}
        if len(nums) > 2:
            args["tile_cm"] = nums[2]
        return "tiles.calc", args
    if m := _RECIPE_RX.match(t):
        return "recipe.scale", {"text": m.group(1), "factor": next(g for g in m.groups()[1:] if g)}
    if m := _SIZE_RX.match(t):
        g = [x for x in m.groups() if x]
        if g[0].lower() in ("xs", "s", "m", "l", "xl", "xxl", "3xl"):
            return "size.convert", {"size": g[0], "kind": "shirt"}
        return "size.convert", {"size": g[0], "kind": "shoe", "sex": "men"}
    if m := _DICE_RX.match(t):
        return "dice.roll", {"expr": m.group(1) or m.group(2)}
    if m := _CONTRAST_RX.match(t):
        return "contrast.ratio", {"color1": m.group(1), "color2": m.group(2)}
    if m := _WATT_RX.match(t):
        g = [x for x in m.groups() if x]
        if t.startswith("watts for"):
            return "watt.amps", {"amps": g[0], "volts": g[1] if len(g) > 1 else "220"}
        return "watt.amps", {"watts": g[0], "volts": g[1] if len(g) > 1 else "220"}
    if m := _BATTERY_RX.match(t):
        g = [x for x in m.groups() if x]
        return "battery.backup", {"wh": g[0], "load_w": g[1]}
    if m := _SOLAR_RX.match(t):
        g = [x for x in m.groups() if x]
        return "solar.panels", {"daily_wh": g[0], "sun_hours": g[1] if len(g) > 1 else "4.5"}
    if m := _BTU_RX.match(t):
        g = [x for x in m.groups() if x]
        return "btu.ac", {"area_m2": g[0]}
    if m := _COFFEE_RX.match(t):
        g = [x for x in m.groups() if x]
        return "coffee.ratio", {"coffee_g": g[0], "ratio": g[1] if len(g) > 1 else "15"}
    if m := _DOUGH_RX.match(t):
        g = [x for x in m.groups() if x]
        return "dough.hydration", {"flour_g": g[0], "hydration": g[1] if len(g) > 1 else "65"}
    if m := _YEAST_RX.match(t):
        g = [x for x in m.groups() if x]
        kind = {"فوريه": "instant", "ناشفه": "dry", "طازجه": "fresh"}.get(g[1], g[1])
        return "yeast.convert", {"grams": g[0], "kind": kind}
    if m := _OVEN_RX.match(t):
        g = [x for x in m.groups() if x]
        unit = g[1] if len(g) > 1 else "gas"
        unit = {"مئويه": "c", "فهرنهايت": "f"}.get(unit, unit)
        return "oven.temp", {"value": g[0], "unit": unit}
    if m := _RICE_RX.match(t):
        g = [x for x in m.groups() if x]
        kind = {" ابيض": "white", " اسمر": "brown", " white": "white", " brown": "brown"}.get(g[1] if len(g) > 1 else "", "white")
        return "rice.water", {"cups": g[0], "kind": kind}
    if m := _RACE_RX.match(t):
        return "race.predict", {"target_km": m.group(1), "distance_km": m.group(2), "time_min": m.group(3)}
    if m := _ELO_RX.match(t):
        return "elo.calc", {"rating": m.group(1), "opponent": m.group(2), "score": m.group(3)}
    if m := _NOTE_RX.match(t):
        return "note.freq", {"note": m.group(1)}
    if m := _PETAGE_RX.match(t):
        g = [x for x in m.groups() if x]
        kind = {"كلب": "dog", "قط": "cat"}.get(g[0], g[0])
        return "pet.age", {"kind": kind, "years": g[1]}
    if m := _PLANETS_RX.match(t):
        g = [x for x in m.groups() if x]
        return "age.planets", {"years": g[0]}
    if m := _SPELL_RX.match(t):
        return "text.spell", {"text": m.group(1)}
    if m := _CAESAR_RX.match(t):
        return "text.caesar", {"shift": m.group(1), "text": m.group(2)}
    if m := _BINARY_RX.match(t):
        return "text.binary", {"text": m.group(1)}
    if m := _MIX_RX.match(t):
        return "color.mix", {"color1": m.group(1), "color2": m.group(2)}
    if m := _PPI_RX.match(t):
        return "screen.ppi", {"width_px": m.group(1), "height_px": m.group(2), "diagonal_in": m.group(3)}
    if m := _ASPECT_RX.match(t):
        args = {"width": m.group(1), "height": m.group(2)}
        if m.group(3):
            args["target_w"] = m.group(3)
        return "aspect.ratio", args
    if m := _FRACTION_RX.match(t):
        g = [x for x in m.groups() if x]
        return "fraction.simplify", {"num": g[0], "den": g[1]}
    if m := _AMORT_RX.match(t):
        return "amort.table", {"principal": m.group(1), "rate": m.group(2), "months": m.group(3)}
    if m := _RING_RX.match(t):
        g = [x for x in m.groups() if x]
        return "ring.size", {"circumference_mm": g[0]}
    if m := _TV_RX.match(t):
        g = [x for x in m.groups() if x]
        return "tv.distance", {"diagonal_in": g[0]}
    if m := _LETTER_RX.match(t):
        return "grade.letter", {"percent": m.group(1)}
    if m := _PREG_RX.match(t):
        return "pregnancy.week", {"lmp": next(g for g in m.groups() if g)}
    if m := _GOLD_RX.match(t):
        g = [x for x in m.groups() if x]
        args = {"karat": g[0]}
        if len(g) > 1:
            args["price24"] = g[1]
        return "gold.karat", args
    if m := _GEN_RX.match(t):
        g = [x for x in m.groups() if x]
        return "generator.fuel", {"liters": g[0], "load_w": g[1]}
    if m := _LOAD_RX.match(t):
        g = [x for x in m.groups() if x]
        args = {"items": g[0]}
        if len(g) > 1:
            args["capacity_w"] = g[1]
        return "load.calc", args
    if m := _HEATER_RX.match(t):
        return "heater.watts", {"area_m2": next(x for x in m.groups() if x)}
    if m := _TANK_RX.match(t):
        g = [x for x in m.groups() if x]
        if t.startswith("fill"):
            return "tank.calc", {"volume_l": g[0], "flow_lpm": g[1]}
        return "tank.calc", {"length_cm": g[0], "width_cm": g[1], "height_cm": g[2]}
    if m := _CONCRETE_RX.match(t):
        return "concrete.mix", {"m3": next(x for x in m.groups() if x)}
    if m := _BLOCKS_RX.match(t):
        return "blocks.wall", {"area_m2": next(x for x in m.groups() if x)}
    if m := _PAYBACK_RX.match(t):
        g = [x for x in m.groups() if x]
        return "solar.payback", {"cost": g[0], "monthly_kwh": g[1], "price_per_kwh": g[2]}
    if m := _CHARGE_RX.match(t):
        g = [x for x in m.groups() if x]
        return "battery.charge", {"ah": g[0], "amps": g[1]}
    if m := _OVERLAP_RX.match(t):
        g = [x for x in m.groups() if x]
        return "meeting.overlap", {"tz1": g[0], "tz2": g[1]}
    if m := _QUARTER_RX.match(t):
        return "date.quarter", {"date": next(x for x in m.groups() if x)}
    if m := _CRONNEXT_RX.match(t):
        return "cron.next", {"expr": next(x for x in m.groups() if x)}
    if m := _QURAN_RX.match(t):
        return "quran.plan", {"date": next(x for x in m.groups() if x)}
    if m := _PETFOOD_RX.match(t):
        g = [x for x in m.groups() if x]
        kind = {"كلب": "dog", "قط": "cat"}.get(g[0], g[0])
        return "pet.food", {"kind": kind, "kg": g[1]}
    if m := _DONENESS_RX.match(t):
        kind = {"دجاج": "chicken", "لحم بقر": "beef", "ستيك": "steak", "خروف": "lamb", "سمك": "fish",
                "لحم خنزير": "pork", "لحم مفروم": "mince", "كباب": "kebab"}.get(m.group(1) or m.group(2), m.group(1) or m.group(2))
        return "meat.doneness", {"kind": kind}
    if m := _PAN_RX.match(t):
        g = [x for x in m.groups() if x]
        shape = {"دائريه": "round", "مربعه": "square"}.get(g[1], g[1])
        return "pan.convert", {"size_cm": g[0], "shape": shape}
    if m := _PASTA_RX.match(t):
        return "pasta.water", {"grams": next(x for x in m.groups() if x)}
    if m := _SOURDOUGH_RX.match(t):
        g = [x for x in m.groups() if x]
        args = {"starter_g": g[0]}
        if len(g) > 1:
            args["ratio"] = g[1]
        return "sourdough.feed", args
    if m := _VIDEO_RX.match(t):
        g = [x for x in m.groups() if x]
        return "video.size", {"minutes": g[0], "mbps": g[1]}
    if m := _PRINT_RX.match(t):
        g = [x for x in m.groups() if x]
        args = {"width_px": g[0], "height_px": g[1]}
        if len(g) > 2:
            args["dpi"] = g[2]
        return "print.size", args
    if m := _BPM_RX.match(t):
        return "bpm.delay", {"bpm": next(x for x in m.groups() if x)}
    if m := _DICEP_RX.match(t):
        g = [x for x in m.groups() if x]
        n, s = g[0].split("d")
        return "probability.dice", {"n": n, "s": s, "x": g[1]}
    if m := _DIAL_RX.match(t):
        return "dial.code", {"country": next(x for x in m.groups() if x)}
    if m := _QUIT_RX.match(t):
        g = [x for x in m.groups() if x]
        return "quit.savings", {"per_day": g[0], "since": g[1]}
    if _MOON_RX.match(t):
        return "moon.phase", {}
    if _SUN_NOPLACE.match(t):
        return "sun.times", {"place": DEFAULT_CITY}
    for rx in _BETWEEN:
        if m := rx.match(t):
            r = _between(m.group(1), m.group(2), bool(_AR_RX.search(t)))
            if r:
                return "misc.quick", {"kind": "text", "arg": r}
    if m := _AVG.match(t):
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", m.group(1))]
        if len(nums) >= 2:
            ar = bool(_AR_RX.search(t))
            return "misc.quick", {"kind": "text", "arg": (f"المتوسط = {answer_tools._fmt(round(sum(nums) / len(nums), 6))}" if ar else f"Average = {answer_tools._fmt(round(sum(nums) / len(nums), 6))}")}
    for rx in _SPLIT:
        if m := rx.match(t):
            tot, n = float(m.group(1).replace(",", ".")), int(m.group(2))
            if n >= 1:
                ar = bool(_AR_RX.search(t))
                v = answer_tools._fmt(round(tot / n, 2))
                return "misc.quick", {"kind": "text", "arg": (f"لكل واحد: {v}" if ar else f"{v} each")}
    for rx in _TIP:
        if m := rx.match(t):
            pct, amt = float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", "."))
            tip = round(amt * pct / 100, 2)
            f = answer_tools._fmt
            ar = bool(_AR_RX.search(t))
            return "misc.quick", {"kind": "text", "arg": (f"البقشيش {f(tip)}، المجموع {f(round(amt + tip, 2))}" if ar else f"Tip {f(tip)}, total {f(round(amt + tip, 2))}")}
    for kind, rx in _MISC:
        if rx.match(t):
            return "misc.quick", {"kind": kind, "ar": _AR_RX.search(t) is not None}
    if m := _ISDAY.match(t):
        return "misc.quick", {"kind": "isday", "arg": m.group(1) or m.group(2), "ar": _AR_RX.search(t) is not None}
    if m := _DIM.match(t):
        a = m.group(1) or m.group(2).strip()
        if a in _MONTHS_EN or a in _MONTHS_AR:
            return "misc.quick", {"kind": "dim", "arg": a, "ar": _AR_RX.search(t) is not None}
    if _NOW_TIME.match(t):
        return "time.world", {"zones": "Asia/Damascus"}
    if _DAY_NOW.match(t):
        return "date.weekday", {"date": "today"}
    if m := _first(_UNTIL, t):
        d = m.group(1).replace(".", "-").replace("/", "-")
        if re.match(r"\d{1,2}-", d):
            dd, mm, yy = d.split("-")
            d = f"{yy}-{mm.zfill(2)}-{dd.zfill(2)}"
        else:
            yy, mm, dd = d.split("-")
            d = f"{yy}-{mm.zfill(2)}-{dd.zfill(2)}"
        return "time.until", {"when": d, "tz": "Asia/Damascus"}
    if smalltalk(text):
        return "smalltalk", {"text": text}
    # batch 27: bare tomorrow/rain questions (no place) must match before _RAIN and
    # _TOMORROW, whose place groups happily swallow the time word itself.
    if _WEATHER_AFTER_TOMORROW_AR.match(t):
        return "weather.forecast", {"place": DEFAULT_CITY, "days": 3}
    if m := _WEATHER_AFTER_TOMORROW.match(t):
        return "weather.forecast", {"place": _place(m.group(1)) if m.group(1) else DEFAULT_CITY, "days": 3}
    if _WEATHER_TOMORROW_BARE.match(t) or _WEATHER_TOMORROW_BARE_AR.match(t) or _WEATHER_TOMORROW_FIRST_AR.match(t):
        return "weather.forecast", {"place": DEFAULT_CITY, "days": 2}
    if _RAIN_BARE.match(t) or _RAIN_BARE_AR.match(t):
        return "weather.forecast", {"place": DEFAULT_CITY, "days": 2}
    if _RAIN_NOW_BARE.match(t):
        return "weather.now", {"place": DEFAULT_CITY}
    if m := _first(_RAIN, t):
        return "weather.forecast", {"place": _place(m.group(1)), "days": 2}
    if m := _TOMORROW.match(t):
        return "weather.forecast", {"place": _place(m.group(1)), "days": 2}
    if m := _UNIT_RE.match(t):
        f, to = _uw(m.group(3)), _uw(m.group(1))
        if f == "kg" and to in _DIST_UNITS and m.group(3) in ("كيلو", "kilo", "kilos"):
            f = "km"  # كيلو/kilo means kilometers when the target is a distance unit
        if f and to:
            return "unit.convert", {"value": m.group(2).replace(",", "."), "from": f, "to": to}
    if m := re.match(r"^(?:كيف |شو )?(?:الطقس|الجو|طقس|جو)(?: ب| في)? ?([^\d?؟]{2,30}?) (?:غدا|بكرا|بكره|باكر)$", t) or re.match(r"^(?:what(?:'s| is) the )?weather(?: like)? (?:in |for )?([a-z ]{2,30}?) tomorrow$", t):
        return "weather.forecast", {"place": _place(m.group(1)), "days": 2}
    if m := re.match(r"^(?:what(?:'s| is) the |how(?:'s| is) the )?weather(?: like)? tomorrow(?: in| at| for)? " + _PLACE + r"$", t) or re.match(r"^(?:كيف |شو )?(?:الطقس|الجو|طقس|جو) (?:غدا|بكرا|بكره|باكر)(?: في| ب)? ?" + _PLACE + r"$", t):
        return "weather.forecast", {"place": _place(m.group(1)), "days": 2}
    if m := _first(_TIME, t):
        from app import brain
        raw = m.group(1).strip()
        for cand in (raw, raw[1:] if raw[:1] in "بل" else ""):
            z = brain.resolve_tz(cand) if cand else ""
            if z and (z != cand or "/" in z or z.upper() == "UTC"):
                return "time.world", {"zones": z}
    if m := _first(_CONVERT, t):
        f, to = _uw(m.group(2)), _uw(m.group(3))
        if f == "kg" and to in ("km", "mi", "m", "ft", "in") and m.group(2) in ("كيلو", "kilo", "kilos"):
            f = "km"  # كيلو/kilo means kilometers when the target is a distance unit
        if f and to:
            return "unit.convert", {"value": m.group(1).replace(",", "."), "from": f, "to": to}
    for pat, kind in _SPECIAL:
        if m := pat.match(t):
            return "special", {"kind": kind, "nums": m.groups()}
    if m := _first(_PERCENT, re.sub(r"^(?:what(?:'s| is) |كم يساوي |كم |ما هو |احسب )", "", t.replace("٪", "%"))):
        return "percent.calc", {"kind": "of", "x": m.group(1), "y": m.group(2)}
    if m := _PERCENT_IS.match(t) or _PERCENT_IS_EN.match(t):
        return "percent.calc", {"kind": "is", "x": m.group(1), "y": m.group(2)}
    if m := _PERCENT_IS_EN2.match(t):
        return "percent.calc", {"kind": "is", "x": m.group(2), "y": m.group(1)}
    # batch 23 item 8: '25 times 4', 'how much is 25 times 4', 'احسب 25 ضرب 4' -
    # fold the word operators to * and strip the lead-in before the strict math match.
    mt = re.sub(r"\s*(?:times|ضرب)\s*", "*", t)
    mt = re.sub(r"^(?:how much is|احسبلي) ", "", mt)
    if m := _MATH.match(mt):
        return "calc", {"expr": m.group(1)}
    if m := _first(_NEWS, t):
        topic = _TAIL.sub("", m.group(1).strip()).strip()
        if topic in ("اليوم", "today"):
            topic = ""
        return "news.headlines", {"topic": topic}
    if m := _first(_FORECAST, t):
        return "weather.forecast", {"place": _place(m.group(1)), "days": 3}
    if _WEATHER_BARE.match(t):
        return "weather.now", {"place": DEFAULT_CITY}
    if m := _first(_WEATHER, t):
        pl = _place(m.group(1))
        if "ب" + pl in _known_places():
            pl = "ب" + pl
        return "weather.now", {"place": pl}
    if m := _first(_CRYPTO, t):
        return "crypto.price", {"coin": m.group(1).strip()}
    if _PRAYER_BARE.match(t):
        return "prayer.times", {"city": DEFAULT_CITY, "country": DEFAULT_COUNTRY}
    if m := _first(_PRAYER_CITY, t):
        c = _city(m.group(1))
        if "ب" + c in _known_places():
            c = "ب" + c
        country = _CITY_COUNTRY.get(c.lower()) or _CITY_COUNTRY.get(_place(m.group(1)).lower())
        if country:
            return "prayer.times", {"city": c, "country": country}
    # batch 23 item 9: 'فجر دمشق' answers with that city's day times (all five are in the reply).
    if m := _PRAYER_ONE.match(t):
        c = _city(m.group(2))
        if "ب" + c in _known_places():
            c = "ب" + c
        country = _CITY_COUNTRY.get(c.lower()) or _CITY_COUNTRY.get(_place(m.group(2)).lower())
        if country:
            return "prayer.times", {"city": c, "country": country}
    if (m := _first(_PRAYER, t)) and m.group(1).strip() not in ("in", "for", "at"):
        return "prayer.times", {"city": _city(m.group(1)), "country": m.group(2).strip(" ،,")}
    if m := _FX_BARE.match(t):
        return "fx.rate", {"amount": "1", "from": _FX_BARE_CODE[m.group(1)], "to": _FX_BARE_TARGET}
    if m := _FX_BARE_EN.match(t):  # batch 23 item 15
        return "fx.rate", {"amount": "1", "from": _FX_BARE_EN_CODE[m.group(1)], "to": _FX_BARE_TARGET}
    if (m := _first(_CUR_PAIR, t)) and _is_cur(m.group(1)) and _is_cur(m.group(2)) and m.group(1) != m.group(2):
        return "fx.rate", {"amount": "1", "from": m.group(1), "to": m.group(2)}
    if (m := _FX_PAIR.match(t)) and _is_cur(m.group(1)) and _is_cur(m.group(2)):
        return "fx.rate", {"amount": "1", "from": m.group(1), "to": m.group(2)}
    if (m := _FX_BKAM.match(t)) and _is_cur(m.group(2)) and _is_cur(m.group(3)):
        return "fx.rate", {"amount": m.group(1) or "1", "from": m.group(2), "to": m.group(3)}
    if (m := _first(_FX, t)) and _is_cur(m.group(2)) and _is_cur(m.group(3)):
        return "fx.rate", {"amount": m.group(1), "from": m.group(2), "to": m.group(3)}
    if m := _UNIT_BKAM.match(t):
        f, to = _uw(m.group(2)), _uw(m.group(3))
        if f == "kg" and to in _DIST_UNITS and m.group(2) in ("كيلو", "kilo", "kilos"):
            f = "km"  # كيلو/kilo means kilometers when the target is a distance unit
        if f and to:
            return "unit.convert", {"value": m.group(1).replace(",", "."), "from": f, "to": to}
    if m := _first(_TEMP, t):
        return "weather.now", {"place": _place(m.group(1))}
    if m := _first(_SUN, t):
        return "sun.times", {"place": _place(m.group(2))}
    if m := _first(_HOLIDAY, t):
        return "holiday.next", {"country": m.group(1).strip()}
    if m := _first(_WHO, t):
        g = m.group(1).strip()
        orig = re.sub(r"\s+", " ", (text or "").translate(_D)).strip(" ?؟!.،,")
        if not g.isascii() and len(g) <= len(orig) and _norm(orig[-len(g):]) == g:
            g = orig[-len(g):]
        if g.isascii():
            orig = re.sub(r"\s+", " ", (text or "")).strip(" ?!.,")
            tail = orig[-len(g):] if len(g) <= len(orig) else g
            person = t.startswith(("who ", "tell me about"))
            g = re.sub(r"^(?:the|a|an) ", "", g.lower())
            if re.search(r"\b(?:richest|poorest|oldest|youngest|smallest|fastest|slowest|most|best|worst|biggest|largest|strongest|cheapest)\b", g):
                return None
            if tail.lower() == g.lower() and tail != tail.lower():
                g = re.sub(r"^(?:[Tt]he|[Aa]n?) ", "", tail)  # the user's own capitals win
            elif person:
                g = g.title()
            else:
                g = g[:1].upper() + g[1:]
        return "wiki.summary", {"title": g}
    return None


_TOOLS: dict[str, Callable[[dict], str]] = {
    "weather.now": live_tools.weather_now, "weather.forecast": live_tools.weather_forecast, "crypto.price": live_tools.crypto_price,
    "prayer.times": live_tools.prayer_times, "fx.rate": live_tools.fx_rate, "holiday.next": live_tools.holiday_next, "wiki.summary": live_tools.wiki_summary,
    "sun.times": live_tools.sun_times, "news.headlines": live_tools.news_headlines, "time.world": answer_tools.time_world, "date.weekday": answer_tools.date_weekday, "time.until": answer_tools.time_until, "unit.convert": answer_tools.unit_convert, "percent.calc": answer_tools.percent_calc,
    "self.fact": lambda a: self_knowledge.fact_text(a["fact"], bool(a.get("ar"))),
    "zakat.calc": answer_tools_b9.zakat_calc, "qibla.direction": answer_tools_b9.qibla_direction, "moon.phase": answer_tools_b9.moon_phase,
    "steps.convert": answer_tools_b13.steps_convert, "eid.countdown": answer_tools_b13.eid_countdown, "hijri.today": answer_tools_b13.hijri_today,
    "easter.date": answer_tools_b13.easter_date, "password.gen": answer_tools_b13.password_gen, "date.dayofyear": answer_tools_b13.day_of_year,
    "water.intake": answer_tools_b13.water_intake, "ideal.weight": answer_tools_b13.ideal_weight, "bp.category": answer_tools_b13.bp_category,
    "heart.zones": answer_tools_b13.heart_zones, "pomodoro.plan": answer_tools_b13.pomodoro_plan, "word.goal": answer_tools_b13.word_goal,
    "attendance.calc": answer_tools_b13.attendance_calc, "paint.calc": answer_tools_b13.paint_calc, "phone.info": answer_tools_b13.phone_info,
    "unit.price": answer_tools_b13.unit_price, "rule.three": answer_tools_b13.rule_three, "budget.split": answer_tools_b13.budget_split,
    "number.words_ar": answer_tools_b13.arabic_number_words, "digit.convert": answer_tools_b13.digit_convert,
    "feels.like": answer_tools_b13.feels_like, "period.next": answer_tools_b13.period_next,
    "arabic.strip_tashkeel": answer_tools_b13.arabic_strip_tashkeel, "arabic.normalize": answer_tools_b13.arabic_normalize,
    "protein.goal": answer_tools_b17.protein_goal, "caffeine.limit": answer_tools_b17.caffeine_limit,
    "onerm.calc": answer_tools_b17.onerm_calc, "plate.loading": answer_tools_b17.plate_loading,
    "cgpa.calc": answer_tools_b17.cgpa_calc, "zodiac.sign": answer_tools_b17.zodiac_sign,
    "chinese.zodiac": answer_tools_b17.chinese_zodiac, "leap.year": answer_tools_b17.leap_year,
    "date.from_dayofyear": answer_tools_b17.date_from_dayofyear, "age.days": answer_tools_b17.age_days,
    "tip.calc": answer_tools_b17.tip_calc, "currency.denominations": answer_tools_b17.currency_denominations,
    "overtime.pay": answer_tools_b17.overtime_pay, "data.plan": answer_tools_b17.data_plan,
    "text.rot13": answer_tools_b17.text_rot13, "text.reverse": answer_tools_b17.text_reverse,
    "text.palindrome": answer_tools_b17.text_palindrome, "epoch.convert": answer_tools_b17.epoch_convert,
    "cron.explain": answer_tools_b17.cron_explain, "url.parse": answer_tools_b17.url_parse,
    "tiles.calc": answer_tools_b17.tiles_calc, "recipe.scale": answer_tools_b17.recipe_scale,
    "size.convert": answer_tools_b17.size_convert, "dice.roll": answer_tools_b17.dice_roll,
    "contrast.ratio": answer_tools_b17.contrast_ratio,
    "watt.amps": answer_tools_b21.watt_amps, "battery.backup": answer_tools_b21.battery_backup,
    "solar.panels": answer_tools_b21.solar_panels, "btu.ac": answer_tools_b21.btu_ac,
    "coffee.ratio": answer_tools_b21.coffee_ratio, "dough.hydration": answer_tools_b21.dough_hydration,
    "yeast.convert": answer_tools_b21.yeast_convert, "oven.temp": answer_tools_b21.oven_temp,
    "rice.water": answer_tools_b21.rice_water, "race.predict": answer_tools_b21.race_predict,
    "elo.calc": answer_tools_b21.elo_calc, "note.freq": answer_tools_b21.note_freq,
    "pet.age": answer_tools_b21.pet_age, "age.planets": answer_tools_b21.age_planets,
    "text.spell": answer_tools_b21.text_spell, "text.caesar": answer_tools_b21.text_caesar,
    "text.binary": answer_tools_b21.text_binary, "color.mix": answer_tools_b21.color_mix,
    "screen.ppi": answer_tools_b21.screen_ppi, "aspect.ratio": answer_tools_b21.aspect_ratio,
    "fraction.simplify": answer_tools_b21.fraction_simplify, "amort.table": answer_tools_b21.amort_table,
    "ring.size": answer_tools_b21.ring_size, "tv.distance": answer_tools_b21.tv_distance,
    "grade.letter": answer_tools_b21.grade_letter,
    "pregnancy.week": answer_tools_b25.pregnancy_week, "gold.karat": answer_tools_b25.gold_karat,
    "generator.fuel": answer_tools_b25.generator_fuel, "load.calc": answer_tools_b25.load_calc,
    "heater.watts": answer_tools_b25.heater_watts, "tank.calc": answer_tools_b25.tank_calc,
    "concrete.mix": answer_tools_b25.concrete_mix, "blocks.wall": answer_tools_b25.blocks_wall,
    "solar.payback": answer_tools_b25.solar_payback, "battery.charge": answer_tools_b25.battery_charge,
    "meeting.overlap": answer_tools_b25.meeting_overlap, "date.quarter": answer_tools_b25.date_quarter,
    "cron.next": answer_tools_b25.cron_next, "quran.plan": answer_tools_b25.quran_plan,
    "pet.food": answer_tools_b25.pet_food, "meat.doneness": answer_tools_b25.meat_doneness,
    "pan.convert": answer_tools_b25.pan_convert, "pasta.water": answer_tools_b25.pasta_water,
    "sourdough.feed": answer_tools_b25.sourdough_feed, "video.size": answer_tools_b25.video_size,
    "print.size": answer_tools_b25.print_size, "bpm.delay": answer_tools_b25.bpm_delay,
    "probability.dice": answer_tools_b25.probability_dice, "dial.code": answer_tools_b25.dial_code,
    "quit.savings": answer_tools_b25.quit_savings,
    "misc.quick": lambda a: _misc(a["kind"], a.get("arg", ""), bool(a.get("ar"))),
    "smalltalk": lambda a: smalltalk(a["text"]) or "",
    "special": lambda a: special_calc(a["kind"], a["nums"]) or (_ for _ in ()).throw(ValueError("not math")),
    "calc": lambda a: calc(a["expr"]) or (_ for _ in ()).throw(ValueError("not math")),
}


def _provider_answer(text: str, allowed: frozenset[str] | None = None) -> str | None:
    from app import public_catalog_registry
    from app.catalog_scope_hold import HELD_ORIGINAL_IDS
    from app.verified_source_reply import ProviderReply, ProviderStatus

    if allowed is None or "crossref" in allowed:
        from app import crossref_lookup

        if citation := crossref_lookup.parse_request(text):
            return ProviderReply(crossref_lookup.answer(**citation), "Crossref")
    if allowed is None or "open-library" in allowed:
        from app import open_library_lookup

        if book := open_library_lookup.parse_request(text):
            return ProviderReply(open_library_lookup.answer(**book), "Open Library")
    routes = (
        ("gbif", public_catalog_registry.LazyLookup("app.crop_taxonomy"), "GBIF"),
        ("usgs-earthquakes", public_catalog_registry.LazyLookup("app.usgs_lookup"), "USGS"),
        ("nasa-image-library", public_catalog_registry.LazyLookup("app.nasa_library"), "NASA"),
        ("the-met", public_catalog_registry.LazyLookup("app.met_collection"), "The Met"),
        ("wikidata", public_catalog_registry.LazyLookup("app.wikidata_lookup"), "Wikidata"),
        ("open-food-facts", public_catalog_registry.LazyLookup("app.food_barcode"), "Open Food Facts"),
        ("internet-archive", public_catalog_registry.LazyLookup("app.archive_lookup"), "Internet Archive"),
        ("nws", public_catalog_registry.LazyLookup("app.nws_station"), "US National Weather Service"),
        ("ror", public_catalog_registry.LazyLookup("app.ror_lookup"), "Research Organization Registry"),
        ("uk-parliament", public_catalog_registry.LazyLookup("app.uk_parliament"), "UK Parliament"),
        ("spdx", public_catalog_registry.LazyLookup("app.spdx_lookup"), "SPDX"),
        ("us-census", public_catalog_registry.LazyLookup("app.census_state"), "US Census Bureau"),
        ("github-releases", public_catalog_registry.LazyLookup("app.public_release"), "GitHub public releases"),
        ("nasa-power", public_catalog_registry.LazyLookup("app.ag_climate"), "NASA POWER"),
        ("usgs-water", public_catalog_registry.LazyLookup("app.water_station"), "USGS Water Data"),
        ("eurostat", public_catalog_registry.LazyLookup("app.eurostat_population"), "Eurostat"),
        ("pypi", public_catalog_registry.LazyLookup("app.pypi_lookup"), "PyPI"),
        ("npm", public_catalog_registry.LazyLookup("app.npm_downloads"), "npm Registry"),
        ("art-institute-of-chicago", public_catalog_registry.LazyLookup("app.artic_lookup"), "Art Institute of Chicago"),
        ("bls", public_catalog_registry.LazyLookup("app.bls_unemployment"), "U.S. Bureau of Labor Statistics"),
        ("nobel-prize", public_catalog_registry.LazyLookup("app.nobel_lookup"), "NobelPrize.org"),
        ("datacite", public_catalog_registry.LazyLookup("app.datacite_lookup"), "DataCite"),
        ("nasa-exoplanets", public_catalog_registry.LazyLookup("app.exoplanet_lookup"), "NASA Exoplanet Archive"),
        ("ietf", public_catalog_registry.LazyLookup("app.ietf_rfc"), "IETF Datatracker"),
        ("iana", public_catalog_registry.LazyLookup("app.iana_zone"), "IANA Time Zone Database"),
        ("mbta", public_catalog_registry.LazyLookup("app.mbta_station"), "MassDOT (MBTA)"),
        ("govuk-bank-holidays", public_catalog_registry.LazyLookup("app.uk_bank_holiday"), "GOV.UK Bank Holidays"),
        ("noaa-tide-station", public_catalog_registry.LazyLookup("app.noaa_tide_station"), "NOAA CO-OPS"),
        ("maven-central", public_catalog_registry.LazyLookup("app.maven_version"), "Maven Central"),
        ("canada-geonames", public_catalog_registry.LazyLookup("app.canada_geoname"), "Natural Resources Canada CGNDB"),
        ("uk-dataset", public_catalog_registry.LazyLookup("app.uk_dataset"), "UK National Data Library"),
        ("cleveland-art", public_catalog_registry.LazyLookup("app.cleveland_art"), "Cleveland Museum of Art"),
        ("hal-archive", public_catalog_registry.LazyLookup("app.hal_metadata"), "HAL open archive"),
        ("france-education", public_catalog_registry.LazyLookup("app.france_education"), "French Ministry of Education (DNE)"),
        ("france-commune", public_catalog_registry.LazyLookup("app.france_commune"), "French API Geo"),
        ("uk-parliament-bills", public_catalog_registry.LazyLookup("app.uk_bill"), "UK Parliament Bills"),
        ("us-federal-register", public_catalog_registry.LazyLookup("app.us_register"), "FederalRegister.gov"),
        ("nyc-open-data", public_catalog_registry.LazyLookup("app.nyc_catalog"), "NYC Open Data"),
        ("canada-open-government", public_catalog_registry.LazyLookup("app.canada_dataset"), "Canada Open Government"),
        ("frankfurter-fx", public_catalog_registry.LazyLookup("app.frankfurter_rate"), "Frankfurter"),
        ("uk-ons-cpih", public_catalog_registry.LazyLookup("app.ons_cpih"), "UK Office for National Statistics"),
        ("iana-media-types", public_catalog_registry.LazyLookup("app.iana_media"), "IANA Media Types"),
        ("gitlab-public-projects", public_catalog_registry.LazyLookup("app.gitlab_public_project"), "GitLab public projects"),
        ("denmark-statbank", public_catalog_registry.LazyLookup("app.denmark_statbank"), "Statistics Denmark StatBank"),
        ("getty-aat", public_catalog_registry.LazyLookup("app.getty_aat"), "Getty Art & Architecture Thesaurus"),
        ("doaj-journal", public_catalog_registry.LazyLookup("app.doaj_journal"), "Directory of Open Access Journals"),
        ("rubygems-versions", public_catalog_registry.LazyLookup("app.rubygems_version"), "RubyGems.org"),
        ("unesco-thesaurus", public_catalog_registry.LazyLookup("app.unesco_concept"), "UNESCO Thesaurus"),
        ("nuget-releases", public_catalog_registry.LazyLookup("app.nuget_release"), "NuGet.org"),
        ("abs-dataflow", public_catalog_registry.LazyLookup("app.abs_catalog"), "Australian Bureau of Statistics"),
        ("statfin-catalog", public_catalog_registry.LazyLookup("app.statfin_table"), "Statistics Finland"),
        ("spain-open-data", public_catalog_registry.LazyLookup("app.spain_dataset"), "Datos.gob.es"),
        ("citybikes-directory", public_catalog_registry.LazyLookup("app.citybikes_directory"), "CityBikes"),
        ("rijksmuseum-object", public_catalog_registry.LazyLookup("app.rijksmuseum_object"), "Rijksmuseum"),
        ("w3c-specifications", public_catalog_registry.LazyLookup("app.w3c_specification"), "W3C specifications"),
        ("nbp-rates", public_catalog_registry.LazyLookup("app.nbp_rate"), "Narodowy Bank Polski"),
        ("apache-projects", public_catalog_registry.LazyLookup("app.apache_catalog"), "Apache Software Foundation"),
        ("unicode-cldr-language", public_catalog_registry.LazyLookup("app.cldr_language"), "Unicode CLDR"),
        ("commoncrawl-catalog", public_catalog_registry.LazyLookup("app.commoncrawl_catalog"), "Common Crawl catalog"),
        ("fdroid-display", public_catalog_registry.LazyLookup("app.fdroid_app"), "F-Droid"),
        ("cbs-statline", public_catalog_registry.LazyLookup("app.cbs_statline"), "Statistics Netherlands StatLine"),
        ("packagist-release", public_catalog_registry.LazyLookup("app.packagist_release"), "Packagist"),
        ("unhcr-syrian-refugees", public_catalog_registry.LazyLookup("app.unhcr_syria"), "UNHCR Refugee Population Statistics Database"),
        ("unesco-intangible-heritage", public_catalog_registry.LazyLookup("app.unesco_heritage"), "UNESCO Intangible Cultural Heritage DataHub"),
        ("hdx-syria-education", public_catalog_registry.LazyLookup("app.hdx_syria"), "HDX Syria education catalog"),
        ("nasa-power-solar", public_catalog_registry.LazyLookup("app.syria_solar"), "NASA POWER solar"),
    ) + public_catalog_registry.ROUTES
    for slug, lookup, label in routes:
        if slug in HELD_ORIGINAL_IDS or (allowed is not None and slug not in allowed):
            continue
        if result := lookup(text):
            return result if isinstance(result, ProviderStatus) else ProviderReply(result, label)
    return None

def answer(text: str, last_offer: str = "", *, enable_provider_lookups: bool = False, provider_allowlist: frozenset[str] | None = None) -> str | None:
    """The finished answer, or None when the message is not a clear live question or the source has nothing (the brain then takes over).
    last_offer is the offer the previous bot reply ended with (batch 24 item 22): the same
    offer twice in a row is dropped, matching the planner path's repeat guard."""
    from app import provider_directory

    if directory := provider_directory.lookup(text or "", enable_provider_lookups, provider_allowlist):
        return directory
    if enable_provider_lookups and (provider_allowlist is None or provider_allowlist):
        provider = _provider_answer(text or "", provider_allowlist) if provider_allowlist is not None else _provider_answer(text or "")
        if provider is not None:
            return provider
    r = route(text)
    if not r:
        return None
    try:
        out = _TOOLS[r[0]](r[1])
    except ValueError:
        return None
    if out and re.search(r"[\u0600-\u06FF]", text or ""):
        out = _arabic_date(r[0], out)
    if out:
        from app import suggestions

        sug = suggestions.for_answer(r[0], out, ar=bool(_AR_RX.search(text or "")), last_offer=last_offer)
        if sug:
            out = out + "\n" + sug
            from app.observability import log_event

            log_event("suggestion.shown", tool=r[0], surface="quick")
    return out


_AR_DAYS = {"Monday": "الاثنين", "Tuesday": "الثلاثاء", "Wednesday": "الأربعاء", "Thursday": "الخميس", "Friday": "الجمعة", "Saturday": "السبت", "Sunday": "الأحد"}


def _arabic_date(tool: str, out: str) -> str:
    """Arabic wording for the date answers (the other tools already localize through localize_reply)."""
    if tool == "date.weekday":
        m = re.match(r"(\S+) is a (\w+)$", out)
        if m and m.group(2) in _AR_DAYS:
            return f"{m.group(1)} هو يوم {_AR_DAYS[m.group(2)]}"
    if tool == "time.until":
        m = re.match(r"in: (\d+) days (\d+) hours (\d+) minutes$", out)
        if m:
            return f"باقي {m.group(1)} يوم و{m.group(2)} ساعة و{m.group(3)} دقيقة"
        m = re.match(r"(\d+) days (\d+) hours (\d+) minutes ago$", out)
        if m:
            return f"مضى {m.group(1)} يوم و{m.group(2)} ساعة و{m.group(3)} دقيقة"
    return out
