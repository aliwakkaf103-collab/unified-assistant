# `scripts/traceability_check.py`

Developer page for `scripts/traceability_check.py` (84 lines), read at base commit `0ac4617a`. Checks which file paths named in `docs/TRACEABILITY_MATRIX.md` exist now, and writes `docs/TRACEABILITY_STATUS.md` (task J07).

## What it does

- `parse_matrix()` (line 25) reads table rows that start with a number (`ROW_RE`, line 20) and keeps domain, phase, baseline and the target cell.
- `judge_targets()` (line 38) takes every backtick token in the target cell (`TICK_RE`, line 21), splits on commas, and treats a token as a path when it contains `/` or ends in a known extension (`EXTS`, line 22) and does not start with `GET `, `POST `, `/api` or `/health`. Paths are tested with `(root / path).exists()` and sorted into `found`, `missing` and `not_path`.
- `report()` (line 55) builds the markdown table and a totals line.
- `main()` (line 72) prints the report, or with `--write` writes `docs/TRACEABILITY_STATUS.md`. It always exits 0.

The baseline status column of the matrix is not touched. The report says only that a file exists, not that the domain works (generated header, lines 58 and 59).

## Who calls it

Nobody automatically. `docs/TRACEABILITY_STATUS.md` is its output and `docs/dev/REPO_MAP.md` lists it. Tests: `tests/unit/test_traceability_check_j07.py` (cases not read).

## Not verified

Whether the committed `TRACEABILITY_STATUS.md` is current: the script was not run for this page.
