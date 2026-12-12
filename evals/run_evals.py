#!/usr/bin/env python3
"""A30 evaluation harness (engine 10, batch 8). See evals/DESIGN.md.

Runs the frozen bilingual caseset against the LOCAL code (never prod, no
account creation, no writes to live services). Tier 1 is pure routing; tier 2
mocks httpx inside live_tools; tier 3 is opt-in and skipped unless a model key
is present. Always exits 0 unless --strict is given (non-blocking report).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from unittest.mock import patch

EVALS = Path(__file__).resolve().parent
ROOT = EVALS.parent
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

AR_INDIC = "٠١٢٣٤٥٦٧٨٩"
RAW_ERROR_MARKERS = ("Traceback", "httpx.", "Exception", "Error:", "status_code")


def caseset_hash() -> str:
    h = hashlib.sha256()
    for f in sorted((EVALS / "cases").glob("*.jsonl")):
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()[:16]


def load_cases() -> list[dict]:
    cases = []
    for f in sorted((EVALS / "cases").glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                cases.append(json.loads(line))
    return cases


class _FakeResp:
    def __init__(self, payload):
        self._p = payload
        self.status_code = 200
        self.content = b"x"

    def json(self):
        return self._p

    @property
    def text(self):
        return getattr(self, "_text", None) or json.dumps(self._p, ensure_ascii=False)

    def raise_for_status(self):
        return None


MOCKS = {
    "coingecko_btc": {"coingecko": {"bitcoin": {"usd": 61234, "usd_24h_change": 1.5}}},
    "coingecko_eth": {"coingecko": {"ethereum": {"usd": 3050, "usd_24h_change": -0.8}}},
    "erapi_usd_eur": {"er-api": {"result": "success", "rates": {"EUR": 0.92}, "time_last_update_utc": "Wed, 09 Dec 2026 00:00:01 +0000"}},
    "erapi_eur_usd": {"er-api": {"result": "success", "rates": {"USD": 1.09}, "time_last_update_utc": "Wed, 09 Dec 2026 00:00:01 +0000"}},
    "openmeteo_current": {
        "geocoding": {"results": [{"name": "Damascus", "country": "Syria", "latitude": 33.5, "longitude": 36.3}]},
        "forecast": {"current": {"temperature_2m": 18.5, "weather_code": 1, "wind_speed_10m": 12.0, "relative_humidity_2m": 40, "time": "2026-12-09T02:00"}},
    },
    "openmeteo_daily": {
        "geocoding": {"results": [{"name": "Aleppo", "country": "Syria", "latitude": 36.2, "longitude": 37.1}]},
        "forecast": {"daily": {"time": ["2026-12-09", "2026-12-10", "2026-12-11"], "weather_code": [1, 61, 3], "temperature_2m_max": [20, 18, 19], "temperature_2m_min": [10, 9, 11], "precipitation_probability_max": [0, 60, 20]}},
    },
    "openmeteo_sun": {
        "geocoding": {"results": [{"name": "Damascus", "country": "Syria", "latitude": 33.5, "longitude": 36.3}]},
        "forecast": {"daily": {"time": ["2026-12-09"], "sunrise": ["2026-12-09T06:30"], "sunset": ["2026-12-09T16:45"]}},
    },
    "aladhan": {"aladhan": {"data": {"timings": {"Fajr": "05:00", "Sunrise": "06:30", "Dhuhr": "12:00", "Asr": "15:00", "Maghrib": "17:30", "Isha": "19:00"}}}},
    "nager": {"nager.at": [{"date": "2026-12-25", "name": "Christmas Day"}, {"date": "2027-01-01", "name": "New Year's Day"}]},
    "wikipedia": {"wikipedia.org": {"title": "Albert Einstein", "extract": "German-born theoretical physicist who developed relativity."}},
    "bing_rss": {"bing.com": "RSSXML"},
    "geo_empty": {"geocoding": {"results": []}},
    "coingecko_empty": {"coingecko": {}},
    "wikipedia_empty": {"wikipedia.org": {"title": "Nope", "extract": ""}},
    "nager_empty": {"nager.at": []},
    "nager_past": {"nager.at": [{"date": "2020-01-01", "name": "New Year's Day"}]},
    "erapi_bad": {"er-api": {"result": "error", "rates": {}}},
}


def _fake_get(payloads):
    rss = (
        "<?xml version='1.0'?><rss version='2.0'><channel>"
        "<item><title>Test headline one</title><link>https://example.com/a1</link><pubDate>Wed, 09 Dec 2026 01:00:00 GMT</pubDate></item>"
        "<item><title>Test headline two</title><link>https://news.example.org/b2</link><pubDate>Wed, 09 Dec 2026 02:00:00 GMT</pubDate></item>"
        "</channel></rss>"
    )

    def get(url, params=None, timeout=None, headers=None, follow_redirects=None):
        for marker, payload in payloads.items():
            if marker in url:
                if payload == "RSSXML":
                    r = _FakeResp({})
                    r._text = rss
                    return r
                return _FakeResp(payload)
        raise AssertionError(f"unexpected URL in mocked case: {url}")

    return get


def check_output(out: str | None, expect: dict) -> list[str]:
    problems: list[str] = []
    if expect.get("clean_handoff"):
        if out is not None:
            problems.append(f"expected clean handoff (None), got output: {out[:80]!r}")
        return problems
    if out is None:
        problems.append("expected an answer, got None (handoff to the brain)")
        return problems
    for needle in expect.get("output_contains", []):
        if needle not in out:
            problems.append(f"missing {needle!r} in output")
    if expect.get("western_digits") and any(ch in out for ch in AR_INDIC):
        problems.append("output uses Arabic-Indic digits (product decision: Western digits)")
    if expect.get("no_raw_error") and any(m in out for m in RAW_ERROR_MARKERS):
        problems.append("output leaks a raw error marker")
    return problems


def run_case(case: dict, qa, lt) -> dict:
    expect = case["expect"]
    problems: list[str] = []
    actual = None
    if case["tier"] == 1:
        r = qa.route(case["input"])
        actual = r
        if expect.get("no_route"):
            if r is not None:
                problems.append(f"expected no route, got {r}")
        else:
            if r is None:
                problems.append("expected a route, got None")
            else:
                tool, args = r
                if tool != expect["route"]:
                    problems.append(f"route {tool!r} != expected {expect['route']!r}")
                for k, v in (expect.get("args") or {}).items():
                    got = args.get(k)
                    if json.dumps(got, ensure_ascii=False, sort_keys=True) != json.dumps(v, ensure_ascii=False, sort_keys=True) and got != v:
                        problems.append(f"arg {k}={got!r} != expected {v!r}")
    elif case["tier"] == 2:
        mock = case["mock"]
        lt._CACHE.clear()
        lt._CALLS.clear()
        if mock == "outage":
            def boom(*a, **k):
                raise lt.httpx.TransportError("simulated outage")

            side = boom
        elif mock == "none":
            side = None  # network-free tool (calc, units, dates): no patching needed
        else:
            side = _fake_get(MOCKS[mock])
        try:
            if side is None:
                out = qa.answer(case["input"])
            else:
                with patch.object(lt.httpx, "get", side_effect=side):
                    out = qa.answer(case["input"])
        except Exception as exc:  # noqa: BLE001 - a raised exception is itself a finding
            out = None
            problems.append(f"raised {type(exc).__name__}: {str(exc)[:80]}")
        actual = out
        problems.extend(check_output(out, expect))
    elif case["tier"] == 3:
        return run_tier3(case)
    else:
        problems.append(f"tier {case['tier']} not implemented in this harness")
    return {"id": case["id"], "tier": case["tier"], "lang": case["lang"], "ok": not problems, "problems": problems, "actual": repr(actual)[:160]}


def run_tier3(case: dict) -> dict:
    """Model-output checks. Opt-in: they call the configured model endpoint, so they
    run only when A30_EVAL_MODEL_KEY is present in the environment, and they never
    touch prod. When no key is set the case is SKIPPED (reported, never silently):
    ok=False would fail a frozen case nobody verified, ok=True would claim an unrun
    check, so skipped is its own state. Freeze tier-3 expectations only after one
    keyed run has observed them.
    """
    import os

    if not os.environ.get("A30_EVAL_MODEL_KEY"):
        return {"id": case["id"], "tier": 3, "lang": case["lang"], "ok": None, "problems": ["skipped: A30_EVAL_MODEL_KEY not set"], "actual": "skipped"}
    # Keyed run: POST the input to a caller-supplied local endpoint and apply the
    # case's structural checks (language match, Western digits, no flattery opener).
    # The endpoint is env-configured so this never hardcodes a live URL.
    import urllib.request

    endpoint = os.environ.get("A30_EVAL_MODEL_URL", "http://127.0.0.1:8000/api/v1/chat/completions")
    req = urllib.request.Request(
        endpoint,
        data=json.dumps({"input": case["input"], "key": os.environ["A30_EVAL_MODEL_KEY"]}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            out = str(json.loads(resp.read().decode()).get("output") or "")
    except Exception as exc:  # noqa: BLE001
        return {"id": case["id"], "tier": 3, "lang": case["lang"], "ok": False, "problems": [f"model call failed: {type(exc).__name__}"], "actual": ""}
    return {"id": case["id"], "tier": 3, "lang": case["lang"], "ok": not (p := check_output(out, case["expect"])), "problems": p, "actual": out[:160]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true", help="exit 1 on any failure or regression vs the previous run")
    args = ap.parse_args()

    from app import live_tools as lt
    from app import quick_answers as qa

    version = (EVALS / "CASESET_VERSION").read_text(encoding="utf-8").strip()
    chash = caseset_hash()
    cases = load_cases()
    started = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())

    results = [run_case(c, qa, lt) for c in cases]
    tier3_cases = [c for c in cases if c["tier"] == 3]
    tier3_skipped = not tier3_cases

    def count(pred):
        return sum(1 for r in results if pred(r))

    per_tier = {}
    for r in results:
        per_tier.setdefault(r["tier"], []).append(r)
    per_lang = {}
    for r in results:
        per_lang.setdefault(r["lang"], []).append(r)

    passed = count(lambda r: r["ok"] is True)
    skipped = count(lambda r: r["ok"] is None)
    total = len(results)

    prev = None
    latest_json = EVALS / "reports" / "latest.json"
    if latest_json.exists():
        try:
            prev = json.loads(latest_json.read_text(encoding="utf-8"))
        except ValueError:
            prev = None
    prev_pass = {r["id"] for r in prev["results"] if r["ok"] is True} if prev else set()
    regressions = [r["id"] for r in results if r["ok"] is False and r["id"] in prev_pass]
    fixed = [r["id"] for r in results if r["ok"] is True and prev and r["id"] not in prev_pass and any(p["id"] == r["id"] for p in prev["results"])]

    lines = [
        f"# A30 eval report - {started}",
        "",
        f"Caseset version {version} (sha256 {chash}), {total} cases. Non-blocking run.",
        "",
        f"**{passed}/{total} passed.**" + (f" ({skipped} skipped)" if skipped else ""),
        "",
        "| Scope | Passed | Total |",
        "|---|---|---|",
    ]
    for tier in sorted(per_tier):
        rows = per_tier[tier]
        lines.append(f"| tier {tier} | {sum(1 for r in rows if r['ok'] is True)} | {len(rows)} |")
    for lang in sorted(per_lang):
        rows = per_lang[lang]
        lines.append(f"| lang {lang} | {sum(1 for r in rows if r['ok'] is True)} | {len(rows)} |")
    lines.append("")
    lines.append(f"Tier 3 (model output): {skipped} skipped (no A30_EVAL_MODEL_KEY), {sum(1 for r in results if r['tier'] == 3 and r['ok'] is True)} passed; model checks run only with a key, never against prod.")
    if prev:
        lines.append(f"Delta vs previous report ({prev.get('started', '?')}): {len(regressions)} regressions, {len(fixed)} fixed.")
    else:
        lines.append("No previous report: this is the baseline.")
    if regressions:
        lines.append(f"REGRESSIONS: {regressions}")
    failures = [r for r in results if r["ok"] is False]
    if failures:
        lines += ["", "## Failures", ""]
        for r in failures:
            case = next(c for c in cases if c["id"] == r["id"])
            lines.append(f"- `{r['id']}` (tier {r['tier']}, {r['lang']}): input {case['input']!r}")
            for p in r["problems"]:
                lines.append(f"  - {p}")
            lines.append(f"  - actual: {r['actual']}")

    report = "\n".join(lines) + "\n"
    stamp = time.strftime("%Y-%m-%d-%H%M", time.gmtime())
    (EVALS / "reports" / f"{stamp}.md").write_text(report, encoding="utf-8")
    (EVALS / "reports" / "latest.md").write_text(report, encoding="utf-8")
    latest_json.write_text(json.dumps({"started": started, "version": version, "hash": chash, "results": results}, ensure_ascii=False, indent=1), encoding="utf-8")

    print(report)
    if args.strict and (failures or regressions):
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
