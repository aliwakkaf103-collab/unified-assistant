# backup_status — backup report ingest

Source module: `apps/api/app/backup_status.py`
Base commit: `9f75c92` (verified identical on current main `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25`).

## What it does

`backup_status.py` is the write-only ingest for the weekly Neon backup
result (M8). The backup itself runs outside the app
(`scripts/neon_backup.py`), so it reports its outcome here and the app
stores that outcome as one audit row. Nothing in this module performs,
schedules, or verifies a backup; it only records a report and lets a
monitor read the newest one back. The module docstring states the same
design: off by default, no migration, one `audit_events` row per report.

## Routes / entry points

One route, registered by `register_backup_status`:

- `POST /api/v1/ops/backup-report` → `post_backup_report`, status 201.
  `register_backup_status` mounts it on the FastAPI app with
  `summary="Report a backup result (token, off by default)"` and tag
  `Operations`. The app wires it in `app/main.py` via
  `register_backup_status(app)`.

`post_backup_report` accepts a `BackupReport` body:

- `ok: bool` (required) — whether the backup run succeeded.
- `bytes: int`, default 0, `0..10**13` — dump size.
- `table_data_entries: int`, default 0, `0..100000` — table count.
- `sha256: str`, default `""`, max 64 chars — dump hash; when present it
  must be exactly 64 hex characters or `post_backup_report` raises 400
  (`VALIDATION_ERROR`).

## What calls it

- `scripts/neon_backup.py` — `report()` POSTs the result to the route
  (only when run with `--report-url` and `--report-token-file`);
  `main()` calls `report()` with `{"ok": False}` on failure paths and
  with `{"ok": True, "bytes", "table_data_entries", "sha256"}` on
  success. A failed delivery never raises and never changes the
  script's exit code.
- `app/services/monitors.py` — `check_backup` imports
  `latest_report` and `report_config` from this module and alerts the
  report tenant's owners when the report is missing, failed, or older
  than `A30_BACKUP_MAX_AGE_DAYS` (default 8 days). `run_monitors`
  calls `check_backup` for each tenant and counts the result in
  `backup_notified`.
- No other code in the API imports this module; the route has no web UI
  and no other caller.

## Off by default / auth

`report_config` reads `A30_BACKUP_REPORT_TOKEN` and
`A30_BACKUP_REPORT_TENANT_ID` from the environment and returns `None`
unless both are non-empty. `post_backup_report`:

- returns 404 (`NOT_FOUND`) when `report_config` is `None` — the route
  is effectively absent until both variables are set;
- requires `Authorization: Bearer <token>` and compares it with
  `hmac.compare_digest` (constant time); a missing or wrong token
  raises 401 (`UNAUTHENTICATED`);
- the token grants only this one write-only report and nothing else.

## What it reads and writes

Reads:

- Environment: `A30_BACKUP_REPORT_TOKEN`,
  `A30_BACKUP_REPORT_TENANT_ID` (`report_config`).
- Database: `post_backup_report` runs
  `SELECT 1 FROM tenants WHERE id = ?` inside `db_session(tenant_id=...)`
  and 404s when the configured tenant does not exist.
  `latest_report` runs
  `SELECT occurred_at, outcome FROM audit_events WHERE tenant_id = ? AND action = ? ORDER BY occurred_at DESC LIMIT 1`
  with `action = ACTION` (`"backup.reported"`).

Writes:

- One `audit_events` row per accepted report. `post_backup_report`
  calls `record_audit_event` (`app/helpers.py`) with
  `tenant_id` = the configured tenant, `actor_type="system"`,
  `actor_id=None`, `action=ACTION` (`"backup.reported"`),
  `resource_type="backup"`, `resource_id=None`,
  `outcome="success"` when `body.ok` else `"failed"`, and
  `metadata={"bytes", "table_data_entries", "sha256"}` (the hash
  lower-cased). It writes nothing else: no backup file, no other
  table, no migration. The response is
  `ok_response(request, {"recorded": True}, status_code=201)`.

`latest_report` is a read helper, not a route: it returns
`{"at": datetime, "ok": bool}` for the newest `backup.reported` event
of a tenant, or `None` when there is none. It parses a string
`occurred_at` with `datetime.fromisoformat` and forces UTC when the
value has no timezone.

## Tests

`tests/unit/test_backup_status_m8.py` (`TestBackupStatus`, 6 tests)
covers this module end-to-end through the real app (`TestClient(app)`):

- `test_01_off_by_default_is_404_even_with_a_token` — the route 404s
  while `report_config` is unset.
- `test_02_token_required_and_validated` — auth and body validation of
  `post_backup_report`.
- `test_03_monitor_only_when_configured` — `check_backup` does nothing
  unless reporting is configured for that tenant.
- `test_04_monitor_states` — `check_backup` / `latest_report`
  behaviour for missing, failed, and stale reports.
- `test_05_other_tenants_unaffected` — reports and alerts are scoped
  to the configured tenant.
- `test_06_script_reports_never_break_exit_and_carry_no_paths` —
  `neon_backup.py`'s `report()` never raises and the payload carries
  no paths.

No other test file names this module: `test_backup_pref_m8.py`,
`test_neon_backup_guard_b7.py`, and `test_backup_export_h07.py` do not
reference `backup_status`, `post_backup_report`, or `latest_report`.
The tests were read, not run here, so no pass/fail is claimed.

## Related docs

- `docs/BACKUP_STATUS.md` — operator view: setup steps, the monitor
  notification (`monitor_backup`), and the limits (a report proves the
  script finished, not that a dump is restorable).
