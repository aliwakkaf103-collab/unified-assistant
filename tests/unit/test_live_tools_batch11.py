import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)
import unittest
from unittest import mock

from app import live_tools as lt
from app import answer_tools as at


def _fake(routes):
    def get(url, params, text=False):
        for k, v in routes.items():
            if k in url:
                if isinstance(v, Exception):
                    raise v
                return v(params) if callable(v) else v
        raise ValueError(lt._UNAVAILABLE)
    return get


class LiveTools(unittest.TestCase):
    def test_registered_and_prompt_fits(self):
        for t in ("web.search", "prayer.times", "weather.now", "fx.rate", "crypto.price"):
            self.assertIn(t, at.TOOLS)
        from app import brain
        self.assertLess(len(brain.GUIDE) + len(brain.capabilities_text(__import__("app.chat_actions", fromlist=["x"]).TOOLS, {})), 16000)

    def test_weather(self):
        r = {"geocoding": {"results": [{"name": "Damascus", "country": "Syria", "latitude": 33.5, "longitude": 36.3}]},
             "forecast": {"current": {"temperature_2m": 13.2, "weather_code": 3, "wind_speed_10m": 5, "relative_humidity_2m": 60, "time": "2026-12-07T13:15"}}}
        with mock.patch.object(lt, "_get", _fake(r)):
            out = lt.weather_now({"place": "Damascus"})
        self.assertIn("13.2°C", out); self.assertIn("overcast", out); self.assertIn("observed 2026-12-07 13:15", out)

    def test_weather_unknown_place(self):
        with mock.patch.object(lt, "_get", _fake({"geocoding": {"results": []}})):
            with self.assertRaises(ValueError):
                lt.weather_now({"place": "zzzz"})

    def test_fx(self):
        r = {"open.er-api": {"result": "success", "rates": {"EUR": 0.5}, "time_last_update_utc": "Mon, 07 Dec 2026 00:02:31 +0000"}}
        with mock.patch.object(lt, "_get", _fake(r)):
            out = lt.fx_rate({"from": "usd", "to": "eur", "amount": 10})
        self.assertIn("10 USD = 5.00 EUR", out); self.assertIn("updated Mon, 07 Dec 2026", out)
        with self.assertRaises(ValueError):
            lt.fx_rate({"from": "us", "to": "eur"})

    def test_crypto(self):
        r = {"coingecko": {"bitcoin": {"usd": 47932, "usd_24h_change": -1.234}}}
        with mock.patch.object(lt, "_get", _fake(r)):
            out = lt.crypto_price({"coin": "Bitcoin"})
        self.assertIn("47,932 USD", out); self.assertIn("-1.2%", out)
        with mock.patch.object(lt, "_get", _fake(r)):
            with self.assertRaises(ValueError):
                lt.crypto_price({"coin": "nonexistent"})

    def test_search_and_miss_wiki(self):
        def api(p):
            if p.get("list") == "search":
                return {"query": {"search": [{"title": "Eiffel Tower"}, {"title": "Paris"}]}}
            return {"query": {"pages": {"1": {"extract": "A tower in Paris."}}}}
        with mock.patch.object(lt, "_get", _fake({"wikipedia": api})):
            out = lt.wiki_search({"query": "eiffel"})
        self.assertIn("Eiffel Tower: A tower in Paris.", out); self.assertIn("Wikipedia en", out); self.assertIn("Also: Paris", out)
        with mock.patch.object(lt, "_get", _fake({"wikipedia": {"query": {"search": []}}})):
            self.assertIn("only search Wikipedia", lt.wiki_search({"query": "qqq"}))

    def test_arabic_uses_ar_wiki_and_failure_is_clean(self):
        seen = []
        def api(p):
            seen.append(p); return {"query": {"search": []}}
        with mock.patch.object(lt, "_get", lambda u, p: (seen.append(u), api(p))[1]):
            lt.wiki_search({"query": "دمشق"})
        self.assertIn("https://ar.wikipedia.org/w/api.php", seen)
        with mock.patch.object(lt, "_get", _fake({})):
            self.assertIn("no reliable results", at.run("web.search", {"query": "x"}))

    def test_get_failure_is_clean_and_cached(self):
        lt._CACHE.clear()
        with mock.patch.object(lt.httpx, "get", side_effect=RuntimeError("secret internals")):
            with self.assertRaises(ValueError) as c:
                lt._get("https://example.invalid/x", {})
        self.assertNotIn("secret", str(c.exception))
        calls = []
        class R:
            content = b"{}"
            def raise_for_status(self): pass
            def json(self): return {"a": 1}
        with mock.patch.object(lt.httpx, "get", lambda *a, **k: (calls.append(1), R())[1]):
            lt._get("https://h/x", {"q": 1}); lt._get("https://h/x", {"q": 1})
        self.assertEqual(len(calls), 1)

    def test_telegram_web_search_runs_live_not_device(self):
        from app import telegram_channel as tc
        self.assertTrue(tc.wants_web_search("رو دور ع غوغل عن دمشق"))


class LiveTools2(unittest.TestCase):
    def test_forecast_and_sun(self):
        geo = {"results": [{"name": "Damascus", "country": "Syria", "latitude": 1, "longitude": 2}]}
        daily = {"time": ["2026-12-08", "2026-12-09"], "temperature_2m_max": [15, 16], "temperature_2m_min": [5, 6],
                 "precipitation_probability_max": [10, 80], "weather_code": [0, 63], "sunrise": ["2026-12-08T07:27"], "sunset": ["2026-12-08T17:26"]}
        with mock.patch.object(lt, "_get", _fake({"geocoding": geo, "forecast": {"daily": daily}})):
            out = lt.weather_forecast({"place": "Damascus", "days": 2})
            sun = lt.sun_times({"place": "Damascus"})
        self.assertIn("2026-12-09: 6 to 16°C, rain, rain chance 80%", out)
        self.assertIn("sunrise 07:27, sunset 17:26", sun)
        with self.assertRaises(ValueError):
            lt.weather_forecast({"place": "x", "days": "many"})

    def test_prayer(self):
        t = {"data": {"timings": {"Fajr": "05:57 (EET)", "Sunrise": "07:26", "Dhuhr": "12:26", "Asr": "15:09", "Maghrib": "17:27", "Isha": "18:50"}}}
        with mock.patch.object(lt, "_get", _fake({"aladhan": t})):
            out = lt.prayer_times({"city": "Damascus", "country": "Syria"})
        self.assertIn("Fajr 05:57", out); self.assertNotIn("EET", out); self.assertIn("check your mosque", out)
        with mock.patch.object(lt, "_get", _fake({"aladhan": {"data": {}}})):
            with self.assertRaises(ValueError):
                lt.prayer_times({"city": "x", "country": "y"})

    def test_holidays(self):
        rows = [{"date": "2000-01-01", "name": "Old"}, {"date": "2999-01-01", "name": "Far"}, {"date": "2999-02-01", "name": "Far2"}]
        with mock.patch.object(lt, "_get", _fake({"nager": rows})):
            self.assertIn("2999-01-01 Far; 2999-02-01 Far2", lt.holiday_next({"country": "us"}))
            self.assertIn("Old", lt.holiday_list({"country": "US", "year": 2026}))
            with self.assertRaises(ValueError):
                lt.holiday_list({"country": "Narnia1"})
            with self.assertRaises(ValueError):
                lt.holiday_list({"country": "US", "year": 1900})
        with mock.patch.object(lt, "_get", _fake({"nager": []})):
            with self.assertRaises(ValueError):
                lt.holiday_next({"country": "ZZ"})

    def test_wiki_summary(self):
        with mock.patch.object(lt, "_get", _fake({"wikipedia": {"title": "Damascus", "extract": "Capital of Syria."}})):
            self.assertIn("Damascus: Capital of Syria. (Wikipedia en", lt.wiki_summary({"title": "Damascus"}))
        with mock.patch.object(lt, "_get", _fake({"wikipedia": {}})):
            with self.assertRaises(ValueError):
                lt.wiki_summary({"title": "Nope"})
        with mock.patch.object(lt, "_get", _fake({"wikipedia": {"extract": "x"}})):
            lt.wiki_summary({"title": "a/b?c"})


RSS = """<?xml version="1.0"?><rss><channel><item><title>Ajaz Anis - Answers</title><link>https://www.answers.com/x</link><description>Record   holder\nfor baldest</description></item>
<item><title>Bad</title><link>javascript:alert(1)</link><description>x</description></item>
<item><title>Two</title><link>https://b.example/2</link><description>baldest too</description></item></channel></rss>"""


class WebSearch(unittest.TestCase):
    def test_parse_filters_and_cleans(self):
        rows = lt.parse_bing_rss(RSS)
        self.assertEqual([r["url"] for r in rows], ["https://www.answers.com/x", "https://b.example/2"])
        self.assertEqual(rows[0]["snippet"], "Record holder for baldest")

    def test_parse_refuses_entities_and_garbage(self):
        self.assertEqual(lt.parse_bing_rss('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><rss/>'), [])
        self.assertEqual(lt.parse_bing_rss("not xml"), [])

    def test_web_search_uses_bing_then_falls_back_to_wiki(self):
        with mock.patch.object(lt, "_get", lambda u, p, text=False: RSS):
            out = lt.web_search({"query": "baldest"})
        self.assertIn("1. Ajaz Anis - Answers - Record holder for baldest (https://www.answers.com/x)", out)
        self.assertIn("Bing", out); self.assertIn("not verified", out)
        calls = []
        def get(u, p, text=False):
            calls.append(u)
            if "bing" in u:
                raise ValueError(lt._UNAVAILABLE)
            if p.get("list") == "search":
                return {"query": {"search": [{"title": "T"}]}}
            return {"query": {"pages": {"1": {"extract": "E."}}}}
        with mock.patch.object(lt, "_get", get):
            out = lt.web_search({"query": "baldest"})
        self.assertIn("reliable results", out)  # wiki answer shares no key word with the query
        self.assertTrue(any("bing" in c for c in calls))

    def test_irrelevant_bing_retries_with_keywords_then_wiki_relevant(self):
        junk = RSS.replace("Ajaz Anis - Answers", "Wordle").replace("Two", "Bank login").replace("Record   holder\nfor baldest", "play daily")
        seen = []
        def get(u, p, text=False):
            if "bing" in u:
                seen.append(p["q"]); return junk if len(seen) == 1 else RSS
            raise AssertionError("wiki not needed")
        with mock.patch.object(lt, "_get", get):
            out = lt.web_search({"query": "who is the baldest man"})
        self.assertEqual(seen, ["who is the baldest man", "baldest man"]); self.assertIn("Ajaz Anis", out)

    def test_calm_reply_guard(self):
        from app import telegram_channel as tc
        rude = "يا زلمة رجعت لنفس القصة! خلصنا من الحكي الفاضي وروح ع شاشة المهام شغلك."
        out = tc.calm_reply(rude, "مين أصلع واحد")
        self.assertNotIn("شاشة المهام", out); self.assertTrue(out)
        self.assertEqual(tc.calm_reply("Paris. Go to the tasks screen.", "capital of France?"), "Paris.")
        self.assertEqual(tc.calm_reply(rude, "افتح الواتساب"), rude)
        self.assertEqual(tc.calm_reply("Paris.", "capital?"), "Paris.")


class Batch11b(unittest.TestCase):
    def test_stale_cache_on_outage_and_rate_limit(self):
        lt._CACHE.clear(); lt._CALLS.clear()
        class R:
            content = b"{}"
            def raise_for_status(self): pass
            def json(self): return {"a": 1}
        with mock.patch.object(lt.httpx, "get", lambda *a, **k: R()):
            lt._get("https://h.example/x", {"q": 1})
        key = next(iter(lt._CACHE)); old = lt._CACHE[key]
        lt._CACHE[key] = (old[0] - 1000, old[1])  # expired but under 1 hour
        with mock.patch.object(lt.httpx, "get", side_effect=RuntimeError("down")):
            self.assertEqual(lt._get("https://h.example/x", {"q": 1}), {"a": 1})
        lt._CACHE[key] = (old[0] - 5000, old[1])  # too old
        with mock.patch.object(lt.httpx, "get", side_effect=RuntimeError("down")):
            with self.assertRaises(ValueError):
                lt._get("https://h.example/x", {"q": 1})
        lt._CALLS["busy.example"] = [lt.time.time()] * lt._LIMIT_PER_MIN
        with self.assertRaises(ValueError) as c:
            lt._get("https://busy.example/y", {})
        self.assertIn("too fast", str(c.exception))
        lt._CALLS.clear(); lt._CACHE.clear()

    def test_aliases(self):
        self.assertEqual(lt.cur_code("دولار"), "USD"); self.assertEqual(lt.cur_code(" eur "), "EUR"); self.assertEqual(lt.cur_code("ليرة سورية"), "SYP")
        self.assertEqual(lt.country_code("سوريا"), "SY"); self.assertEqual(lt.country_code("de"), "DE")
        seen = []
        with mock.patch.object(lt, "_get", lambda u, p, text=False: (seen.append(u), {"bitcoin": {"usd": 1.0}})[1]):
            lt.crypto_price({"coin": "BTC"})
        self.assertTrue(seen)
        r = {"open.er-api": {"result": "success", "rates": {"SYP": 13000}, "time_last_update_utc": "x"}}
        with mock.patch.object(lt, "_get", _fake(r)):
            self.assertIn("SYP", lt.fx_rate({"from": "دولار", "to": "SYP"}))
        with mock.patch.object(lt, "_get", _fake({"nager": [{"date": "2999-01-01", "name": "N"}]})):
            self.assertIn("in SY", lt.holiday_next({"country": "سوريا"}))

    def test_one_result_per_site(self):
        xml = "<rss><channel>" + "".join(f"<item><title>t{i}</title><link>https://www.a.com/{i}</link><description>d</description></item>" for i in range(3)) + "<item><title>o</title><link>https://b.com/</link></item></channel></rss>"
        self.assertEqual([r["url"] for r in lt.parse_bing_rss(xml)], ["https://www.a.com/0", "https://b.com/"])


class Batch13Live(unittest.TestCase):
    def test_num_arg(self):
        self.assertEqual(lt._num_arg("١٢٣٫٥", 1), 123.5); self.assertEqual(lt._num_arg("1,500", 1), 1500.0); self.assertEqual(lt._num_arg(None, 7), 7)
        with self.assertRaises(ValueError):
            lt._num_arg("abc", 1)

    def test_fx_arabic_digits_and_bounds(self):
        r = {"open.er-api": {"result": "success", "rates": {"EUR": 0.5}, "time_last_update_utc": "x"}}
        with mock.patch.object(lt, "_get", _fake(r)):
            self.assertIn("100 USD = 50.00 EUR", lt.fx_rate({"from": "USD", "to": "EUR", "amount": "١٠٠"}))
            for bad in ("-5", "0", "1e99"):
                with self.assertRaises(ValueError):
                    lt.fx_rate({"from": "USD", "to": "EUR", "amount": bad})

    def test_forecast_days_and_holiday_year_arabic_digits(self):
        seen = []
        with mock.patch.object(lt, "_get", lambda u, p, text=False: (seen.append((u, dict(p))), [{"date": "2026-01-01", "name": "N"}])[1]):
            lt.holiday_list({"country": "US", "year": "٢٠٢٦"})
        self.assertIn("/2026/US", seen[0][0])

    def test_clean_query(self):
        for raw, want in [("search google for messi vs ronaldo", "messi vs ronaldo"), ("شوف ع غوغل سعر الدولار", "سعر الدولار"),
                          ("please look up the tallest man", "the tallest man"), ("ابحث عن دمشق", "دمشق"), ("messi", "messi"), ("search", "search")]:
            self.assertEqual(lt.clean_query(raw), want, raw)


class Batch13Query(unittest.TestCase):
    def test_conversational_lead_ins(self):
        self.assertEqual(lt.clean_query("شفلي مين الاجلح"), "مين الاجلح")
        self.assertEqual(lt.clean_query("tell me the tallest man"), "the tallest man")


class Batch13Arabic(unittest.TestCase):
    def test_stems_and_relevance(self):
        self.assertEqual(lt._terms("واطول رجل بالعالم"), ["اطول", "رجل", "عالم"])
        rows = [{"title": "قائمة أطول الناس", "snippet": "اطول رجل في العالم"}, {"title": "أطول رجل", "snippet": ""}]
        self.assertTrue(lt._relevant(rows, lt._terms("واطول رجل بالعالم")))
        self.assertFalse(lt._relevant([{"title": "Wordle", "snippet": "play"}] * 2, lt._terms("who is the baldest man")))
        self.assertEqual(lt._terms("مين الاجلح ومين الأصلع"), ["اجلح", "اصلع"])
