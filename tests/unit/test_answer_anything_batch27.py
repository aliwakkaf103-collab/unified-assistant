"""Batch 27 (ANSWER-ANYTHING round 4): weather-misroute fixes, fresh-fact search
flags (stocks/oil/matches), action-claim guard gaps (dialect send/do + money),
link-honesty hardening (allowed-set punctuation, markdown links, bare domains),
markdown stripping, and small hardening. All 25 items probed failing before the fix.
"""
from app import answer_quality as aq
from app import quick_answers as q

DAM = "damascus"


# --- items 1-10: tomorrow/after-tomorrow/rain weather misroutes -------------
def test_item01_bare_weather_tomorrow_en():
    assert q.route("weather tomorrow") == ("weather.forecast", {"place": DAM, "days": 2})


def test_item02_bare_tomorrow_ar():
    assert q.route("طقس بكرا") == ("weather.forecast", {"place": DAM, "days": 2})


def test_item03_shu_aljaw_tomorrow():
    assert q.route("شو الجو بكرا") == ("weather.forecast", {"place": DAM, "days": 2})


def test_item04_tomorrow_first_ar():
    assert q.route("بكرا شو الجو") == ("weather.forecast", {"place": DAM, "days": 2})


def test_item05_after_tomorrow_bare_en():
    assert q.route("weather after tomorrow") == ("weather.forecast", {"place": DAM, "days": 3})


def test_item06_after_tomorrow_with_place():
    assert q.route("weather after tomorrow in paris") == ("weather.forecast", {"place": "paris", "days": 3})


def test_item07_after_tomorrow_ar():
    assert q.route("طقس بعد بكرا") == ("weather.forecast", {"place": DAM, "days": 3})


def test_item08_rain_tomorrow_bare():
    assert q.route("will it rain tomorrow") == ("weather.forecast", {"place": DAM, "days": 2})


def test_item09_rain_now_bare():
    assert q.route("is it raining") == ("weather.now", {"place": DAM})


def test_item10_rain_tomorrow_ar():
    assert q.route("هل ستمطر بكرا") == ("weather.forecast", {"place": DAM, "days": 2})


# --- items 11-13: fresh-fact search flags -----------------------------------
def test_item11_stock_price_flags_search():
    assert aq.wants_web_search("tesla stock price")
    assert aq.wants_web_search("سعر سهم تسلا")


def test_item12_oil_price_flags_search():
    assert aq.wants_web_search("oil price today")
    assert aq.wants_web_search("سعر النفط")


def test_item13_match_time_flags_search():
    assert aq.wants_web_search("when is the next real madrid match")
    assert aq.wants_web_search("متى المباراة القادمة")


# --- items 14-18: link honesty ----------------------------------------------
def test_item14_allowed_url_trailing_punct_in_grounding():
    out = aq.strip_invented_links("see https://real.com/x for details", grounding_text="source: https://real.com/x, and more")
    assert "https://real.com/x" in out


def test_item15_markdown_link_invented_keeps_anchor_only():
    out = aq.strip_invented_links("here [details](https://invented.com/a) ok")
    assert "details" in out and "invented.com" not in out and "()" not in out


def test_item16_markdown_link_allowed_kept():
    out = aq.strip_invented_links("here [details](https://real.com/a) ok", grounding_text="see https://real.com/a")
    assert "https://real.com/a" in out and "details" in out


def test_item17_bare_domain_invented_stripped():
    out = aq.strip_invented_links("check example.com for more")
    assert "example.com" not in out


def test_item18_domain_grounded_kept_invented_dropped():
    out = aq.strip_invented_links("via news.site/a and foo.com/x", grounding_text="src https://news.site/a")
    assert "news.site/a" in out and "foo.com" not in out


# --- item 19: markdown stripping --------------------------------------------
def test_item19_strip_italic_and_strike():
    assert aq.strip_markdown("a *note* b") == "a note b"
    assert aq.strip_markdown("a ~~old~~ b") == "a old b"
    assert aq.strip_markdown("a **bold** b") == "a bold b"


# --- items 20-22: action-claim guard gaps -----------------------------------
def test_item20_dialect_send_claims_guarded():
    assert aq.guard_action_claims("بعتلك الرسالة") == aq.CHAT_ACTION_CLAIM_FALLBACK
    assert aq.guard_action_claims("رديت عليه") == aq.CHAT_ACTION_CLAIM_FALLBACK


def test_item21_money_claims_guarded():
    assert aq.guard_action_claims("اشتريت الباقة") == aq.CHAT_ACTION_CLAIM_FALLBACK
    assert aq.guard_action_claims("دفعت الفاتورة") == aq.CHAT_ACTION_CLAIM_FALLBACK
    assert aq.guard_action_claims("I bought the package") == aq.CHAT_ACTION_CLAIM_FALLBACK
    assert aq.guard_action_claims("I paid the bill") == aq.CHAT_ACTION_CLAIM_FALLBACK


def test_item22_dialect_do_claims_guarded():
    assert aq.guard_action_claims("عملتلك المهمة") == aq.CHAT_ACTION_CLAIM_FALLBACK
    assert aq.guard_action_claims("خلصت المهمة") == aq.CHAT_ACTION_CLAIM_FALLBACK
    assert aq.guard_action_claims("I finished the task") == aq.CHAT_ACTION_CLAIM_FALLBACK


# --- items 23-24: hardening --------------------------------------------------
def test_item23_sanitize_question_tiny_limit():
    out = aq.sanitize_question("hello", 0)
    assert out == "h…" and len(out) == 2
    assert aq.sanitize_question("hello", 1) == "h…"


def test_item24_failure_line_all_kinds_resolve():
    assert aq.failure_line("search_failed", False) == "I couldn't search right now, try again in a minute."
    assert aq.failure_line("rate_limited", True) == "طلبات كتير هلق، جرب بعد دقيقة."
    assert aq.failure_line("empty", False) == "I don't have a solid answer right now. Ask me again in a moment."


# --- item 25: regression net - pre-existing behavior unchanged ---------------
def test_item25_regression_existing_routes_and_guards():
    assert q.route("weather in damascus tomorrow") == ("weather.forecast", {"place": DAM, "days": 2})
    assert q.route("الجو بكرا بدمشق") == ("weather.forecast", {"place": "دمشق", "days": 2})
    assert q.route("weather in paris") == ("weather.now", {"place": "paris"})
    clean = "الطقس اليوم مشمس ودرجة الحرارة ٢٥."
    assert aq.guard_action_claims(clean) == clean
    assert aq.strip_markdown("plain text") == "plain text"
    assert aq.strip_invented_links("no links here") == "no links here"
