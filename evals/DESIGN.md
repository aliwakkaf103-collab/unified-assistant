# A30 evaluation suite (engine 10) - design note, batch 8

Status: proposal for review before the 150 cases are written. 2026-12-09.
Closes part of the gap recorded in `docs/status/ENGINE_10_EVALUATION_GAP.md` (engine 10 "not built").

## Goal

A frozen, bilingual (AR + EN) case set that reruns after changes and answers: did the assistant's answers get worse? First version is a **non-blocking report**: it never fails the gate; it writes a report the owner can read. Promotion to blocking is a separate owner decision later.

## What it runs against

The local app via FastAPI `TestClient` inside pytest-style process, or standalone. Never prod. No account creation, no writes to any live service. Model calls are opt-in only (tier 3 below), matching the standing rule: no model calls or TTS in tests against prod, free tier only.

## Case format (frozen set)

One JSONL file per area under `evals/cases/` (UTF-8, one case per line):

```json
{"id": "route-ar-weather-01", "tier": 1, "lang": "ar", "input": "كيف الجو بدمشق؟", "expect": {"route": "weather", "place": "دمشق"}}
{"id": "contract-fx-01", "tier": 2, "lang": "en", "input": "how much is 100 usd to eur", "mock": "fx", "expect": {"mentions_source": true, "western_digits": true, "no_raw_error": true}}
```

The set has a version (`evals/CASESET_VERSION`) and a sha256 over the case files, printed in every report. Changing a case means bumping the version and adding a line to the evals changelog, so scores stay comparable across runs ("frozen").

## Tiers

- **Tier 1 - routing and normalization (pure, no I/O).** `quick_answers.py` already routes weather, FX, crypto, prayer, holidays, time, sunrise/sunset, temperature, math, units AR + EN without a model. Cases assert the right route (or a clean no-match to the brain) and place/amount extraction, including Arabic-digit and Alef/Ya normalization. Target: ~80 cases (40 AR, 40 EN).
- **Tier 2 - output contract (mocked HTTP).** The tool handlers run with `httpx` mocked to canned payloads. Every answer must name its source and fetch time, use Western digits in both languages, and degrade to one honest sentence on provider failure - no raw errors, no stack traces. Target: ~50 cases.
- **Tier 3 - model-output checks (opt-in, off by default).** Format/compliance checks on real model answers (Syrian Arabic when addressed in Arabic, no flattery openers, instruction compliance). Runs only when a key is present in the environment; skipped otherwise and reported as skipped, never silently. Target: ~20 cases.

Total: 150 cases.

## Harness

`evals/run_evals.py`:
1. Loads cases, verifies the caseset hash.
2. Runs tiers 1-2 always, tier 3 when opted in.
3. Scores each case pass/fail with deterministic checkers (route equality, substring/regex, language detection, digit-script check). No LLM judging in v1.
4. Writes `evals/reports/YYYY-MM-DD-HHMM.md` plus `latest.md`: totals per tier and per language, every failing case with input and expected/actual, the delta against the previous report ("no worse than the last run" made visible), tier-3 skip status.
5. Exit code 0 even with failing cases (non-blocking); `--strict` returns 1 on any failure or regression for future gate promotion.

## Gate integration

`scripts/pre_push_gate.sh` gains one line at the end: `python evals/run_evals.py || true`, printing the report path. The gate stays exactly as green as before; the report is additive.

## Out of scope for v1

LLM-as-judge scoring, hallucination grading against sources, performance benchmarks, per-agent evaluation (engine 02's gate keeps its own records). Each is a later batch if the owner wants it.

## Batch plan

1. This note + harness skeleton + caseset versioning + 12 proving cases (4 per area across tiers 1-2), report generated. <- review point
2. Fill tier 1 to ~80 and tier 2 to ~50, all reviewed against the tool code, not invented behavior.
3. Tier 3 checks + docs (runbook line, INDEX entry, CONTEXT.md "what works" line) + gate wiring.

Counts above are targets; the final per-tier split is whatever honest coverage of the real tools produces - no padding to hit 150.
