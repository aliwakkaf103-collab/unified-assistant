# `scripts/monitors_dry_run.py`

Dry run for the monitors in `app/services/monitors.py`: stuck tasks and site checks.

## What it does

Two modes (`monitors_dry_run.py:3-17`). Scenario (default, `scenario`, `:92`): on a scratch database it registers a throwaway tenant, seeds one stuck and one fresh task, starts a local HTTP server (200, 500, closed port), runs `check_stuck_tasks` and `check_sites`, and asserts the notifications. Probe (`--probe`, `probe`, `:66`): read-only against whatever `DATABASE_URL` points to; counts tasks the stuck-task monitor would flag per tenant and GETs each URL in `A30_MONITOR_URLS` once. It creates no notifications.

## Usage

```
python scripts/monitors_dry_run.py                       # scenario, temp sqlite
DATABASE_URL=postgresql://... python scripts/monitors_dry_run.py --scratch-postgres
DATABASE_URL=... A30_MONITOR_URLS=https://host/health python scripts/monitors_dry_run.py --probe
```

## Arguments

- `--probe`: read-only mode (`:176`).
- `--scratch-postgres`: lets scenario mode write to the Postgres in `DATABASE_URL`. Throwaway databases only (`:177`).
- Env: `DATABASE_URL`, `A30_MONITOR_URLS`.

## Exit codes

- `0`: all checks passed; scenario prints `RESULT: ALL PASS` (`:183-184`).
- `1`: a check failed.
- `2`: scenario refused because `DATABASE_URL` is not sqlite and `--scratch-postgres` was not passed (`:94-96`).

## Reads

- Probe: the task table and the monitored URLs. Scenario: its own scratch database.

## Writes

- Scenario: rows in the scratch database (temp sqlite when `DATABASE_URL` is empty). Probe: nothing.
- Both: requests to `127.0.0.1` (scenario) or the listed URLs (probe).

## Called by

- Manual.
- Test: `tests/unit/test_monitors_dry_run_m8.py`.

## Notes

Never run scenario mode against production. The guard at `:94-96` only blocks non-sqlite databases without the flag.

Citations are `file:line` against this tree; line numbers drift, so search for the named function if one has moved.
