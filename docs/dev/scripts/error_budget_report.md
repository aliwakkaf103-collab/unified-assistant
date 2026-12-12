# `scripts/error_budget_report.py`

Turns probe results into an availability and error-budget verdict.

## What it does

Reads JSON lines with an `ok` field and optional `latency_ms` (`parse_lines`, `error_budget_report.py:18`; invalid lines and records without `ok` are skipped). `report` (`:33`) computes availability, allowed failures for the SLO, budget burn, p95 latency of successful probes, and a verdict: `ok` under 0.5 burn, `warning` under 1.0, else `budget-exhausted`; `no-data` for an empty input (`:35-36`, `:43`).

## Usage

```
python scripts/error_budget_report.py results.jsonl [--slo 99.0]
```

## Arguments

- First positional: results file. Without it the script reads stdin (`:65`).
- `--slo PERCENT`: default `99.0` (`:57`, `:60`).

## Exit codes

- Always `0` (`:67`), whatever the verdict. Read the `verdict` field. A bad `--slo` value raises `ValueError`.

## Reads

- The results file or stdin.

## Writes

Prints JSON to stdout.

## Called by

- Manual. `docs/BACKLOG.md` item B125 proposes a monthly run (not wired).
- Test: `tests/unit/test_error_budget_report_h04.py`.

## Notes

No workflow in this tree writes a results file in this format.

Citations are `file:line` against this tree; line numbers drift, so search for the named function if one has moved.
