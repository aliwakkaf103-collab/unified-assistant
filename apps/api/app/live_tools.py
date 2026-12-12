"""Live-data answer tools on free keyless sources: Wikipedia (web.search), Open-Meteo (weather.now),
open.er-api.com (fx.rate), CoinGecko (crypto.price). Fixed hosts only: owner text goes into query parameters, never into a URL host.
Every answer names its source and when the data was fetched or last updated. Any failure is one honest sentence, no raw errors."""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from typing import Any, Callable

import httpx

_UA_BOT = "unified-assistant/1.0 (personal assistant; https://github.com/aliwakkaf103-collab/unified-assistant)"
_UA_BROWSER = "Mozilla/5.0 (compatible; A30-assistant/1.0)"
_TIMEOUT = 6.0
_MAX_BYTES = 200_000
_CACHE: dict[str, tuple[float, Any]] = {}
_TTL = 300.0
_STALE_MAX = 3600.0
_CALLS: dict[str, list[float]] = {}
_LIMIT_PER_MIN = 30


def _allow_call(url: str) -> bool:
    """At most 30 upstream calls a minute per host: keeps the free sources from banning the server."""
    host = url.split("/")[2] if url.count("/") >= 2 else url
    now = time.time()
    q = [t for t in _CALLS.get(host, []) if now - t < 60]
    if len(q) >= _LIMIT_PER_MIN:
        _CALLS[host] = q
        return False
    q.append(now)
    _CALLS[host] = q
    return True
_UNAVAILABLE = "I couldn't reach the live source right now, try again in a minute."

_WMO = {0: "clear sky", 1: "mostly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "fog", 51: "light drizzle", 53: "drizzle", 55: "heavy drizzle",
        61: "light rain", 63: "rain", 65: "heavy rain", 71: "light snow", 73: "snow", 75: "heavy snow", 80: "rain showers", 81: "rain showers",
        82: "heavy showers", 95: "thunderstorm", 96: "thunderstorm with hail", 99: "thunderstorm with hail"}


def _get(url: str, params: dict[str, Any], text: bool = False) -> Any:
    key = ("T" if text else "J") + url + "?" + "&".join(f"{k}={params[k]}" for k in sorted(params))
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < _TTL:
        return hit[1]
    if not _allow_call(url):
        if hit and time.time() - hit[0] < _STALE_MAX:
            return hit[1]
        raise ValueError("I'm searching too fast, wait a minute and ask again.")
    try:
        hdrs = {"User-Agent": _UA_BOT if "wikipedia.org" in url else _UA_BROWSER}
        try:
            r = httpx.get(url, params=params, timeout=_TIMEOUT, headers=hdrs, follow_redirects=False)
            if int(getattr(r, "status_code", 200)) >= 500:
                raise httpx.HTTPStatusError("upstream 5xx", request=r.request, response=r)
        except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError):
            time.sleep(0.4)  # one quick retry for a transient blip
            r = httpx.get(url, params=params, timeout=_TIMEOUT, headers=hdrs, follow_redirects=False)
        r.raise_for_status()
        if len(r.content) > _MAX_BYTES:
            raise ValueError(_UNAVAILABLE)
        data = r.text if text else r.json()
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001
        if hit and time.time() - hit[0] < _STALE_MAX:
            return hit[1]  # an upstream outage serves the last good answer (at most 1 hour old) instead of an error
        raise ValueError(_UNAVAILABLE) from exc
    if len(_CACHE) >= 100:
        for old in sorted(_CACHE, key=lambda k: _CACHE[k][0])[:20]:
            _CACHE.pop(old, None)  # drop the 20 oldest, keep the fresh ones
    _CACHE[key] = (time.time(), data)
    return data


_DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def _num_arg(v: Any, default: float) -> float:
    """A number the way people type it: Arabic-Indic digits, thousands commas, Arabic decimal mark."""
    if v in (None, ""):
        return default
    t = str(v).translate(_DIG).replace("٫", ".").replace(",", "").replace("،", "").replace(" ", "")
    try:
        return float(t)
    except ValueError as exc:
        raise ValueError("that number is not valid") from exc


_QUERY_NOISE = re.compile(r"^\s*(?:(?:please|can you|could you|pls)\s+)?(?:(?:search|google|look\s*up|find|tell\s+me|شوف|شفلي|شوفلي|دور|ابحث|بحث|فتش|قلي|خبرني|احكيلي)(?:\s+(?:for|about|on|عن|لي|ع|على|في))*\s+(?:(?:google|the web|the internet|online|غوغل|جوجل|قوقل|النت|الانترنت)\s*)?(?:(?:for|about|عن|لي|ع|على)\s+)?)", re.I)


def clean_query(q: str) -> str:
    """Drop the 'search google for' lead-in a model or the owner leaves in, keep the actual question."""
    out = _QUERY_NOISE.sub("", q).strip(" .؟?!")
    return out or q.strip()


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _need(args: dict[str, Any], k: str, limit: int = 120) -> str:
    v = re.sub(r"\s+", " ", str(args.get(k) or "")).strip()
    if not v:
        raise ValueError(f"{k} is required")
    return v[:limit]


def wiki_search(args: dict[str, Any]) -> str:
    q = _need(args, "query", 200)
    lang = "ar" if re.search(r"[\u0600-\u06FF]", q) else "en"
    base = f"https://{lang}.wikipedia.org/w/api.php"
    data = _get(base, {"action": "query", "list": "search", "srsearch": q, "srlimit": 3, "format": "json", "srprop": "snippet"})
    hits = (data.get("query") or {}).get("search") or []
    if not hits:
        return f"No Wikipedia result for '{q[:60]}'. I only search Wikipedia, not the whole web. (checked {_utc_now()})"
    title = str(hits[0].get("title") or "")
    ex = _get(base, {"action": "query", "prop": "extracts", "exintro": 1, "explaintext": 1, "exsentences": 2, "titles": title, "format": "json"})
    pages = (ex.get("query") or {}).get("pages") or {}
    text = next((str(p.get("extract") or "") for p in pages.values()), "").strip()
    text = re.sub(r"\s+", " ", text)[:400]
    others = ", ".join(str(h.get("title")) for h in hits[1:])
    out = f"{title}: {text}" if text else title
    return f"{out} (source: Wikipedia {lang}, checked {_utc_now()}; not a live news search)" + (f" Also: {others}." if others else "")


_CTRL = re.compile(r"[\u0000-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2066-\u2069]")


def _clean(t: Any, n: int) -> str:
    return re.sub(r"\s+", " ", _CTRL.sub(" ", str(t or ""))).strip()[:n]


def parse_bing_rss(xml: str, limit: int = 4) -> list[dict[str, str]]:
    """Parse a Bing RSS result page into title/url/snippet rows. DTDs and entities are refused (no XML bombs)."""
    import defusedxml.ElementTree as ET  # pinned dep; stdlib parser is unsafe on untrusted XML
    from defusedxml.common import DefusedXmlException
    from urllib.parse import urlsplit

    if "<!DOCTYPE" in xml[:2000].upper() or "<!ENTITY" in xml.upper():
        return []
    try:
        root = ET.fromstring(xml)
    except (ET.ParseError, DefusedXmlException):
        return []
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for it in root.iter("item"):
        link = _clean(it.findtext("link"), 300)
        if urlsplit(link).scheme not in ("http", "https"):
            continue
        host = urlsplit(link).netloc.lower().removeprefix("www.")
        if host in seen:
            continue
        seen.add(host)
        out.append({"title": _clean(it.findtext("title"), 110), "url": link, "snippet": _clean(it.findtext("description"), 180)})
        if len(out) >= limit:
            break
    return out


_STOP = set("who what which where when why how is are was the a an of in on for to and or do does did me my about tell please search google find look up from with by at it this that"
            " ومين وشو وين مين من هو هي شو ما ماذا هل كم وين أين ليش لماذا كيف في على عن الى إلى و شوف دور ابحث بحث لي".split())


_AR_FOLD = str.maketrans("أإآىة", "اايي" + "ه")


def _stem(w: str) -> str:
    """Fold Arabic letter variants and drop the clitic prefixes (و ب ل ف ك + ال): 'واطول' and 'بالعالم' match 'أطول' and 'العالم' in results."""
    w = w.lower().translate(_AR_FOLD)
    if re.search(r"[\u0600-\u06FF]", w):
        for _ in range(2):
            n = re.sub(r"^(?:ال|[وبلفك](?=ال)|[وفب](?=.{4,}))", "", w)
            if n == w or len(n) < 3:
                break
            w = n
    return w


def _terms(q: str) -> list[str]:
    return [_stem(w) for w in re.findall(r"[\w\u0600-\u06FF]{3,}", q.lower()) if w not in _STOP][:8]


def _relevant(rows: list[dict[str, str]], terms: list[str]) -> bool:
    if not terms:
        return bool(rows)
    texts = [(r["title"] + " " + r["snippet"]).lower().translate(_AR_FOLD) for r in rows]
    keys = sorted(terms, key=len, reverse=True)[: 2 if any(re.search(r"[\u0600-\u06FF]", t) for t in terms) else 1]
    if not any(k in t for k in keys for t in texts):
        return False
    hits = sum(1 for t in texts if any(w in t for w in terms))
    return hits >= min(2, len(rows)) and hits > 0


def _bing(q: str) -> list[dict[str, str]]:
    try:
        return parse_bing_rss(_get("https://www.bing.com/search", {"q": q, "format": "rss", "count": 5}, text=True))
    except ValueError:
        return []


def web_search(args: dict[str, Any]) -> str:
    """General web search through Bing's keyless RSS feed (retried once with just the key words), Wikipedia as the fallback.
    Results are untrusted text, shown as data."""
    q = clean_query(_need(args, "query", 200))
    terms = _terms(q)
    rows = _bing(q)
    if not _relevant(rows, terms) and terms:
        rows = _bing(" ".join(terms))
    if not _relevant(rows, terms):
        try:
            wiki = wiki_search(args)
        except ValueError:
            wiki = ""
        if wiki and not wiki.startswith("No Wikipedia result") and (not terms or any(t in wiki.lower() for t in terms)):
            return wiki
        return f"I searched but found no reliable results for '{q[:60]}'. Try different key words. (checked {_utc_now()})"
    lines = [f"{i}. {r['title']} - {r['snippet']} ({r['url']})" if r["snippet"] else f"{i}. {r['title']} ({r['url']})" for i, r in enumerate(rows, 1)]
    return f"Web results for '{q[:60]}' (Bing, fetched {_utc_now()}; snippets are not verified facts):\n" + "\n".join(lines)


def parse_news_rss(xml: str, limit: int = 5) -> list[dict[str, str]]:
    """Bing News RSS items: title, source site and date. DTDs and entities are refused; the real article link is taken from the click URL."""
    import defusedxml.ElementTree as ET  # pinned dep; stdlib parser is unsafe on untrusted XML
    from defusedxml.common import DefusedXmlException
    from urllib.parse import parse_qs, urlsplit

    if "<!DOCTYPE" in xml[:2000].upper() or "<!ENTITY" in xml.upper():
        return []
    try:
        root = ET.fromstring(xml)
    except (ET.ParseError, DefusedXmlException):
        return []
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for it in root.iter("item"):
        title = _clean(it.findtext("title"), 140)
        link = _clean(it.findtext("link"), 600)
        real = (parse_qs(urlsplit(link).query).get("url") or [link])[0]
        if urlsplit(real).scheme not in ("http", "https") or not title or title.lower() in seen:
            continue
        seen.add(title.lower())
        host = urlsplit(real).netloc.lower().removeprefix("www.")
        out.append({"title": title, "source": host, "date": _clean(it.findtext("pubDate"), 40)[:16], "url": real})
        if len(out) >= limit:
            break
    return out


def news_headlines(args: dict[str, Any]) -> str:
    """Latest headlines for a topic from Bing News' keyless RSS feed (not in the model's tool list, reached by the quick route and /news)."""
    topic = clean_query(str(args.get("topic") or args.get("query") or "").strip()[:120]) or "news"
    ar = bool(re.search(r"[\u0600-\u06FF]", topic))
    rows = []
    for q in (topic, ("اخبار " if ar else "") + topic + ("" if ar else " news")):  # Bing News is erratic: a bare word can come back empty
        rows = parse_news_rss(_get("https://www.bing.com/news/search", {"q": q, "format": "rss", "setlang": "ar" if ar else "en"}, text=True))
        if rows or topic == "news":
            break
    if not rows:
        return f"I searched but found no reliable results for '{topic[:60]}'. Try different key words. (checked {_utc_now()})"
    lines = [f"{i}. {r['title']} ({r['source']}{', ' + r['date'] if r['date'] else ''})" for i, r in enumerate(rows, 1)]
    return f"Latest headlines for '{topic[:60]}' (Bing News, fetched {_utc_now()}; headlines are not verified facts):\n" + "\n".join(lines)


def weather_now(args: dict[str, Any]) -> str:
    place = _need(args, "place", 80)
    g = _get("https://geocoding-api.open-meteo.com/v1/search", {"name": place, "count": 1, "language": "ar" if re.search(r"[\u0600-\u06FF]", place) else "en"})
    res = (g.get("results") or [])
    if not res:
        raise ValueError(f"I couldn't find a place called '{place[:40]}'")
    p = res[0]
    w = _get("https://api.open-meteo.com/v1/forecast", {"latitude": p["latitude"], "longitude": p["longitude"],
             "current": "temperature_2m,weather_code,wind_speed_10m,relative_humidity_2m", "timezone": "auto"})
    c = w.get("current") or {}
    if "temperature_2m" not in c:
        raise ValueError(_UNAVAILABLE)
    desc = _WMO.get(int(c.get("weather_code") or 0), "mixed conditions")
    return (f"{p.get('name')}, {p.get('country', '')}: {c['temperature_2m']}°C, {desc}, wind {c.get('wind_speed_10m')} km/h, "
            f"humidity {c.get('relative_humidity_2m')}% (Open-Meteo, observed {str(c.get('time', ''))[:16].replace('T', ' ')} local time)")


_CUR = {"دولار": "USD", "dollar": "USD", "dollars": "USD", "يورو": "EUR", "euro": "EUR", "euros": "EUR", "ليرة": "SYP", "ليرة سورية": "SYP", "ليرة تركية": "TRY",
        "جنيه": "EGP", "جنيه مصري": "EGP", "ريال": "SAR", "ريال سعودي": "SAR", "دينار": "KWD", "دينار أردني": "JOD", "درهم": "AED", "جنيه استرليني": "GBP", "pound": "GBP"}


def _fold(t: str) -> str:
    return t.translate(str.maketrans("أإآىة", "اايي" + "ه"))


_CUR_FOLDED = {_fold(k): v for k, v in _CUR.items()}


def cur_code(v: str) -> str:
    t = _fold(re.sub(r"\s+", " ", str(v or "")).strip().lower())
    if t in _CUR_FOLDED:
        return _CUR_FOLDED[t]
    if t.startswith("ال") and t[2:] in _CUR_FOLDED:
        return _CUR_FOLDED[t[2:]]
    bare = " ".join(w[2:] if w.startswith("ال") and len(w) > 3 else w for w in t.split())
    if bare in _CUR_FOLDED:
        return _CUR_FOLDED[bare]
    return t.upper()


def _money(v: float) -> str:
    return f"{v:,.2f}" if abs(v) >= 1 else f"{v:.6g}"


def fx_rate(args: dict[str, Any]) -> str:
    a = cur_code(_need(args, "from", 20))
    b = cur_code(_need(args, "to", 20))
    if not (re.fullmatch(r"[A-Z]{3}", a) and re.fullmatch(r"[A-Z]{3}", b)):
        raise ValueError("use 3-letter currency codes like USD and EUR")
    try:
        amount = _num_arg(args.get("amount"), 1.0)
    except ValueError as exc:
        raise ValueError("amount must be a number") from exc
    if not 0 < amount < 1e15:
        raise ValueError("amount must be a positive number")
    d = _get(f"https://open.er-api.com/v6/latest/{a}", {})
    rate = (d.get("rates") or {}).get(b)
    if d.get("result") != "success" or rate is None:
        raise ValueError(f"I have no rate for {a} to {b}")
    upd = str(d.get("time_last_update_utc") or "")[:25]
    return f"{amount:g} {a} = {_money(amount * float(rate))} {b} (rate {float(rate):.6g}, reference rate updated {upd}; not a bank or market-street quote)"


_COINS = {"btc": "bitcoin", "eth": "ethereum", "usdt": "tether", "bnb": "binancecoin", "sol": "solana", "xrp": "ripple", "ada": "cardano", "doge": "dogecoin",
          "ltc": "litecoin", "trx": "tron", "ton": "the-open-network", "بيتكوين": "bitcoin", "بتكوين": "bitcoin", "ايثيريوم": "ethereum", "ايثريوم": "ethereum", "سولانا": "solana", "دوجكوين": "dogecoin", "ريبل": "ripple", "لايتكوين": "litecoin", "تيثر": "tether", "إيثيريوم": "ethereum"}


def crypto_price(args: dict[str, Any]) -> str:
    coin = _need(args, "coin", 40).lower().replace(" ", "-")
    coin = _COINS.get(coin, coin)
    cur = str(args.get("currency") or "usd").lower()[:5]
    if not re.fullmatch(r"[a-z0-9-]+", coin) or not re.fullmatch(r"[a-z]{3,5}", cur):
        raise ValueError("use a coin id like bitcoin and a currency like usd")
    d = _get("https://api.coingecko.com/api/v3/simple/price", {"ids": coin, "vs_currencies": cur, "include_24hr_change": "true"})
    row = d.get(coin)
    if not row or cur not in row:
        raise ValueError(f"I couldn't find a price for '{coin}' in {cur.upper()}")
    ch = row.get(f"{cur}_24h_change")
    return f"{coin}: {row[cur]:,} {cur.upper()}" + (f", {ch:+.1f}% in 24h" if isinstance(ch, (int, float)) else "") + f" (CoinGecko, fetched {_utc_now()}, can lag a minute)"


def _geo(place: str) -> dict[str, Any]:
    g = _get("https://geocoding-api.open-meteo.com/v1/search", {"name": place, "count": 1, "language": "ar" if re.search(r"[\u0600-\u06FF]", place) else "en"})
    res = g.get("results") or []
    if not res:
        raise ValueError(f"I couldn't find a place called '{place[:40]}'")
    return res[0]


def weather_forecast(args: dict[str, Any]) -> str:
    p = _geo(_need(args, "place", 80))
    try:
        days = max(1, min(7, int(_num_arg(args.get("days"), 3))))
    except (TypeError, ValueError) as exc:
        raise ValueError("days must be 1 to 7") from exc
    w = _get("https://api.open-meteo.com/v1/forecast", {"latitude": p["latitude"], "longitude": p["longitude"], "timezone": "auto", "forecast_days": days,
             "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code"})
    d = w.get("daily") or {}
    if not d.get("time"):
        raise ValueError(_UNAVAILABLE)
    rows = []
    for i, day in enumerate(d["time"]):
        desc = _WMO.get(int((d.get("weather_code") or [0] * days)[i] or 0), "mixed")
        rows.append(f"{day}: {d['temperature_2m_min'][i]} to {d['temperature_2m_max'][i]}°C, {desc}, rain chance {d['precipitation_probability_max'][i]}%")
    return f"{p.get('name')}, {p.get('country', '')}: " + "; ".join(rows) + f" (Open-Meteo forecast, fetched {_utc_now()}; forecasts change)"


def sun_times(args: dict[str, Any]) -> str:
    p = _geo(_need(args, "place", 80))
    w = _get("https://api.open-meteo.com/v1/forecast", {"latitude": p["latitude"], "longitude": p["longitude"], "timezone": "auto", "forecast_days": 1, "daily": "sunrise,sunset"})
    d = w.get("daily") or {}
    if not d.get("sunrise"):
        raise ValueError(_UNAVAILABLE)
    return f"{p.get('name')}: sunrise {d['sunrise'][0][11:16]}, sunset {d['sunset'][0][11:16]} on {d['time'][0]}, local time (Open-Meteo)"


_PRAYERS = ("Fajr", "Sunrise", "Dhuhr", "Asr", "Maghrib", "Isha")


def prayer_times(args: dict[str, Any]) -> str:
    city = _need(args, "city", 60)
    country = _need(args, "country", 60)
    day = datetime.now(timezone.utc).strftime("%d-%m-%Y")
    d = _get(f"https://api.aladhan.com/v1/timingsByCity/{day}", {"city": city, "country": country, "method": 3})
    t = (d.get("data") or {}).get("timings") or {}
    if not all(k in t for k in _PRAYERS):
        raise ValueError(f"I couldn't get prayer times for {city[:30]}, {country[:30]}")
    return f"{city}, {day}: " + ", ".join(f"{k} {str(t[k])[:5]}" for k in _PRAYERS) + " (Aladhan, Muslim World League method, local time; check your mosque for exact times)"


_CC = {"syria": "SY", "سوريا": "SY", "germany": "DE", "ألمانيا": "DE", "المانيا": "DE", "turkey": "TR", "تركيا": "TR", "usa": "US", "america": "US", "أمريكا": "US",
       "uk": "GB", "britain": "GB", "france": "FR", "فرنسا": "FR", "egypt": "EG", "مصر": "EG", "jordan": "JO", "الأردن": "JO", "saudi arabia": "SA", "السعودية": "SA",
       "sweden": "SE", "السويد": "SE", "canada": "CA", "كندا": "CA", "uae": "AE", "emirates": "AE", "الإمارات": "AE", "الامارات": "AE"}


def country_code(v: str) -> str:
    t = re.sub(r"\s+", " ", str(v or "")).strip().lower()
    return _CC.get(t, t.upper())


def _holidays(args: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    cc = country_code(_need(args, "country", 30))
    if not re.fullmatch(r"[A-Z]{2}", cc):
        raise ValueError("use a 2-letter country code like US or DE")
    year = int(_num_arg(args.get("year"), datetime.now(timezone.utc).year))
    if not 1975 <= year <= 2075:
        raise ValueError("year must be between 1975 and 2075")
    rows = _get(f"https://date.nager.at/api/v3/PublicHolidays/{year}/{cc}", {})
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"I have no public holiday data for {cc}")
    return cc, rows


def holiday_next(args: dict[str, Any]) -> str:
    cc, rows = _holidays(args)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    nxt = [r for r in rows if str(r.get("date")) >= today][:3]
    if not nxt:
        return f"No more public holidays listed for {cc} this year (Nager.Date, fetched {_utc_now()})."
    return f"Next public holidays in {cc}: " + "; ".join(f"{r['date']} {r.get('name')}" for r in nxt) + " (Nager.Date; some regions differ; Islamic dates are not covered for every country)"


def holiday_list(args: dict[str, Any]) -> str:
    cc, rows = _holidays(args)
    return f"{cc} public holidays: " + "; ".join(f"{r['date']} {r.get('name')}" for r in rows[:25]) + " (Nager.Date)"


def wiki_summary(args: dict[str, Any]) -> str:
    title = _need(args, "title", 120)
    lang = "ar" if re.search(r"[\u0600-\u06FF]", title) else "en"
    from urllib.parse import quote

    d = _get(f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{quote(title.replace(' ', '_'), safe='')}", {})
    text = re.sub(r"\s+", " ", str(d.get("extract") or "")).strip()
    if not text:
        raise ValueError(f"I found no Wikipedia page called '{title[:50]}', try web.search")
    return f"{d.get('title', title)}: {text[:500]} (Wikipedia {lang}, checked {_utc_now()})"


TOOLS: dict[str, tuple[str, Callable[[dict[str, Any]], str]]] = {
    "web.search": ('{"query": str}', web_search),
    "news.headlines": ('{"topic": str}  (latest headlines, RSS sources quoted)', news_headlines),
    "weather.now": ('{"place": city name}', weather_now),
    "fx.rate": ('{"from": "USD", "to": "EUR", "amount": optional n}', fx_rate),
    "weather.forecast": ('{"place": city, "days": 1-7 optional}', weather_forecast),
    "sun.times": ('{"place": city}', sun_times),
    "prayer.times": ('{"city": str, "country": str}', prayer_times),
    "holiday.next": ('{"country": 2-letter code}', holiday_next),
    "holiday.list": ('{"country": 2-letter code, "year": optional}  (public holidays)', holiday_list),
    "wiki.summary": ('{"title": exact page title}', wiki_summary),
    "crypto.price": ('{"coin": "bitcoin", "currency": "usd"}', crypto_price),
}
