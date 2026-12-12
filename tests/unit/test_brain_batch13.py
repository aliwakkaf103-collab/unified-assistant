import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import answer_tools, brain, chat_actions  # noqa: E402


def norm(tool, args):
    out = brain.normalize_calls([{"tool": tool, "args": args}], chat_actions.TOOLS, chat_actions.API_OPS)
    return out[0]


class Batch13(unittest.TestCase):
    def test_every_alias_lands_on_a_real_tool(self):
        for alias, target in brain.TOOL_ALIASES.items():
            self.assertTrue(target in chat_actions.TOOLS, f"{alias} -> {target}")

    def test_live_tool_aliases(self):
        for alias, target in [("Google", "web.search"), ("web_search", "web.search"), ("weather", "weather.now"), ("fx", "fx.rate"),
                              ("Prayer_Times", "prayer.times"), ("bitcoin.price", "crypto.price"), ("holidays", "holiday.list"), ("wikipedia", "wiki.summary")]:
            self.assertEqual(norm(alias, {})["tool"], target, alias)

    def test_search_query_aliases(self):
        for k in ("q", "text", "search", "keywords", "question"):
            self.assertEqual(norm("search", {k: "messi"})["args"], {"query": "messi"}, k)
        self.assertEqual(norm("web.search", {"query": "real", "q": "other"})["args"]["query"], "real")

    def test_weather_place_aliases(self):
        self.assertEqual(norm("weather", {"city": "Damascus"})["args"], {"place": "Damascus"})
        self.assertEqual(norm("forecast", {"location": "Homs", "days": 2})["args"], {"days": 2, "place": "Homs"})
        self.assertEqual(norm("sun.times", {"town": "Aleppo"})["args"], {"place": "Aleppo"})

    def test_fx_aliases(self):
        self.assertEqual(norm("fx", {"base": "USD", "target": "EUR", "value": 5})["args"], {"from": "USD", "to": "EUR", "amount": 5})

    def test_crypto_prayer_holiday_wiki_aliases(self):
        self.assertEqual(norm("crypto", {"symbol": "btc", "vs": "eur"})["args"], {"coin": "btc", "currency": "eur"})
        self.assertEqual(norm("prayer", {"place": "Damascus", "nation": "Syria"})["args"], {"city": "Damascus", "country": "Syria"})
        self.assertEqual(norm("holiday", {"country_code": "DE"})["args"], {"country": "DE"})
        self.assertEqual(norm("wiki", {"topic": "Damascus"})["args"], {"title": "Damascus"})

    def test_empty_real_value_is_filled_and_other_tools_untouched(self):
        self.assertEqual(norm("web.search", {"query": "", "q": "x"})["args"], {"query": "x"})
        self.assertEqual(norm("math.calc", {"q": "1+1"})["args"], {"q": "1+1"})

    def test_prompt_still_fits(self):
        self.assertLess(len(brain.GUIDE), 16000)
