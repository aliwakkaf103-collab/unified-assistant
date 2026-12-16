# `scripts/neon_cu_daily_log.py`

Developer page for `scripts/neon_cu_daily_log.py` (108 lines), read at base commit `0ac4617a`. Appends one CSV row per run with Neon compute counters (task B047). Read-only: only GET requests.

## What it does

`main()` (line 90) fetches `/projects/<id>/endpoints` and `/projects/<id>/branches` through `neon_get()` (line 44), turns them into counters with the pure function `summarize()` (line 61), and appends a row with `append_row()` (line 81). It prints the row as JSON and the log path.

Columns (`FIELDS`, lines 34 to 41): `date`, `endpoints`, `active_time_seconds_total`, `cu_hours_estimate`, `written_data_bytes_total`, `data_transfer_bytes_total`. The CU-hours estimate is the sum over endpoints of `active_time_seconds * cu / 3600`, where `cu` is `current_cu` or else `autoscaling_limit_max_cu` (lines 65 to 69). A missing field counts as 0 (`_num()`, line 54). The docstring warns to check the first live output before trusting the trend.

## Inputs

`NEON_API_KEY` and `NEON_PROJECT_ID` are required (lines 91 to 95, exit code 2 when missing). Optional: `NEON_CU_LOG` (default `neon_cu_daily.csv` in the working directory, line 100) and `NEON_API_BASE` (line 96). The key goes only into the Authorization header.

## Writes

Appends to the CSV and writes the header when the file is new (lines 82 to 86). No database access.

## Who calls it

No workflow references it. The docstring says to run it daily by cron or the weekly CI lane; no such job was found. Listed in `docs/dev/REPO_MAP.md`.

## Tests

`tests/unit/test_neon_cu_log_b47.py` (cases not read for this page).

## Not verified

The real Neon response field names, and any scheduled run.
