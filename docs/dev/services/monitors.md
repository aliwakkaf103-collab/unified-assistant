# monitors — M8 per-source monitors

Source: `apps/api/app/services/monitors.py` (176 lines, base `35575ad`).
Related status page: `docs/status/MONITORS_STATUS.md`.

## What it does

`monitors.py` runs three read-only watchers that raise in-app
notifications through the normal `notifications` table. It never changes
a task or any other row: the only write in the module is the single
`INSERT INTO notifications` in `_notify`. The module docstring states
this explicitly, and the only `INSERT` in the file is that one.

The three watchers:

- Stuck tasks — `check_stuck_tasks` counts tasks in `STUCK_STATUSES`
  (`pending`, `queued`, `running`, `retrying`) whose `updated_at` is
  older than `STUCK_HOURS` (default 6, env `A30_MONITOR_STUCK_HOURS`).
  While any are stuck it notifies every active member of the tenant once
  per UTC day (notification type `monitor_stuck_tasks`, marker
  `{"day": "YYYY-MM-DD"}`).
- Site down — `check_sites` fetches each URL in the operator-set list
  once per pass with `default_fetch`. A status of 0 (unreachable) or
  >= 500 counts as down; anything 1–499 is treated as up. A down URL
  notifies tenant owners only, at most once per URL per 6-hour bucket
  (`SITE_BUCKET_HOURS = 6`, marker `{"url": ..., "bucket": ...}`,
  type `monitor_site_down`).
- Backup — `check_backup` alerts the report tenant's owners when the
  backup report is missing, failed, or older than
  `BACKUP_MAX_AGE_DAYS` (default 8, env `A30_BACKUP_MAX_AGE_DAYS`),
  type `monitor_backup`, marker `{"backup_day": "YYYY-MM-DD"}`. It does
  nothing unless backup reporting is configured and this tenant is the
  report tenant: it calls `report_config` and `latest_report` from
  `app/backup_status.py` and returns early otherwise.

Deduplication and muting live in the shared helper `_notify`: it
re-reads the last 200 notifications of the same type for the user and
compares the marker in Python (payload is `jsonb` on Postgres, so `LIKE`
does not work there), returns `False` when a matching marker already
exists, and returns `False` when `notification_enabled`
(`app/notification_prefs.py`) says the user muted that type. When the
notification is created inside the user's quiet window
(`quiet_now` from `app/quiet_hours.py`), the payload carries
`"quiet": true`, like every other notification creator. All three
monitor types are listed in `NOTIFICATION_TYPES` in
`app/notification_prefs.py` (`monitor_stuck_tasks`,
`monitor_site_down`, `monitor_backup`).

`default_fetch` returns the HTTP status, or 0 when unreachable. It
only accepts `http://` and `https://` URLs (anything else returns 0),
does one `GET` with `User-Agent: a30-monitor` and a 5-second timeout
(`SITE_TIMEOUT_SECONDS = 5.0`), returns the status on `HTTPError`, and
returns 0 on any other exception.

## Entry points

| Function | Purpose |
| --- | --- |
| `run_monitors(*, urls=None, fetch=default_fetch, now=None)` | One pass over all active tenants. Fetches each URL once, then per tenant calls `check_stuck_tasks`, `check_backup`, and `check_sites` (reusing the fetched statuses). Returns `{"tenants", "stuck_notified", "site_down", "site_notified", "backup_notified"}`. |
| `check_stuck_tasks(conn, tenant_id, *, now=None)` | Stuck-task watcher for one tenant. Returns `{"stuck", "notified"}`. |
| `check_sites(conn, tenant_id, urls, *, fetch=default_fetch, now=None)` | Site-down watcher for one tenant. Returns `{"checked", "down", "notified"}`. |
| `check_backup(conn, tenant_id, *, now=None)` | Backup watcher for one tenant. Returns `{"problem", "notified"}`. |
| `default_fetch(url)` | One `GET`, returns the HTTP status or 0. |
| `_notify(conn, tenant_id, user_id, ntype, title, body, marker, now)` | Marker-deduped, mute-aware, quiet-aware insert into `notifications`. Returns `True` when a row was created. |
| `_members(conn, tenant_id, owners_only=False)` | Active member user ids of a tenant; `owners_only=True` restricts to role `owner`. |
| `_dt(v)`, `_iso(now)` | Parse an `updated_at` value to an aware `datetime` (`None` when unparsable); format a `datetime` as ISO with a `Z` suffix. |

## Callers

- `apps/worker/worker/main.py` — `run_monitors_safely` (around line
  953) imports `run_monitors` lazily from `app.services.monitors`,
  logs the stats with `log_event("worker.monitors", ...)`, and never
  raises: any exception is logged as `worker.monitors_failed` and
  `None` is returned. `run_forever` calls it on a timer when
  `MONITORS_ENABLED` is true (see Configuration below). This is the
  only production caller; `apps/api/app/main.py` does not import or
  call this module (its only "monitoring" mentions are the SOC asset
  endpoints, which are unrelated).
- `scripts/monitors_dry_run.py` — a manual dry-run / probe script
  (see Tests below). It is not a production caller.

## What it reads and writes

Reads:

- `tasks.updated_at` and `tasks.status` — `check_stuck_tasks`.
- `tenant_memberships` (active members, optionally owners only) —
  `_members`.
- `tenants` (active tenants) — `run_monitors`.
- `notifications.payload` (last 200 of the same type per user, for
  marker dedupe) — `_notify`.
- Backup reports via `latest_report` / `report_config`
  (`app/backup_status.py`) — `check_backup`.
- The operator-set URLs themselves, one `GET` each — `default_fetch`.

Writes:

- `notifications` only — one row per notified user per marker, via
  `_notify`. Nothing else is inserted, updated, or deleted.

## Configuration

| Env var | Default | Meaning |
| --- | --- | --- |
| `A30_MONITORS_ENABLED` | `false` | Worker flag; the monitors are off unless set to `1`/`true`/`yes`/`on`. Read once at worker import in `apps/worker/worker/main.py` (`MONITORS_ENABLED`). |
| `A30_MONITORS_INTERVAL_SECONDS` | `900` | How often `run_forever` runs the monitors (`MONITORS_INTERVAL_SECONDS`). |
| `A30_MONITOR_URLS` | (empty) | Comma-separated list of URLs for `check_sites`, set by the operator, never by users. Parsed in `run_monitors` when `urls` is not passed. |
| `A30_MONITOR_STUCK_HOURS` | `6` | Stuck threshold (`STUCK_HOURS`). |
| `A30_BACKUP_MAX_AGE_DAYS` | `8` | Backup staleness threshold (`BACKUP_MAX_AGE_DAYS`). |

The budget watcher is separate: `services/budget_warnings.py`
(see the module docstring). The status page
`docs/status/MONITORS_STATUS.md` records that the in-app monitors
are switched off in production as of 2026-12-05.

## Tests that cover it

Tests were read, not run. No test result is claimed here.

- `tests/unit/test_monitors_m8.py` (`TestMonitors`, 8 tests) —
  `test_00_nothing_stuck_no_notification`,
  `test_01_stuck_notifies_once_per_day_and_does_not_touch_tasks`
  (also asserts the task row's status is unchanged),
  `test_02_site_down_owner_dedupe_and_bucket`,
  `test_03_quiet_window_flags_payload`,
  `test_03b_muted_type_is_not_created`,
  `test_04_default_fetch_rejects_non_http`,
  `test_05_worker_flag_off_by_default_and_never_raises`,
  `test_06_run_monitors_end_to_end` (calls `run_monitors` with
  `urls=[]` and asserts at least one tenant).
- `tests/unit/test_monitors_dry_run_m8.py` (`TestDryRun`, 3 tests) —
  `test_scenario_passes_on_temp_sqlite`,
  `test_refuses_postgres_without_flag`,
  `test_probe_is_read_only`; these exercise
  `scripts/monitors_dry_run.py`, which runs `check_stuck_tasks` and
  `check_sites` with the real `urllib` fetch against a local HTTP
  server (200, 500, closed port) and asserts the notifications.
- `tests/unit/test_notification_prefs_monitors_m8.py`
  (`TestMonitorPrefs`, 3 tests) —
  `test_types_listed_default_on`,
  `test_mute_one_per_user_only`,
  `test_all_types_fit_in_one_put`; these cover the monitor
  notification types in the preferences API, not the watchers
  themselves.
- `apps/web/src/subscriber/notificationPrefsMonitors.test.tsx` — a web
  test for the subscriber-side notification preferences UI for the
  monitor types (found in the repo tree; contents not read for this
  page).
