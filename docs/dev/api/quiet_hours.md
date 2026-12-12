# Quiet hours

Developer page for `apps/api/app/quiet_hours.py` (M8: per-user quiet hours for
notifications). Task base commit `9f75c92`; source verified against current
main HEAD `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25` (2026-12-05).

## What it does

`quiet_hours.py` lets each user define a daily quiet window, and marks
notifications created inside that window as silenced instead of dropping them.
A notification created inside the window is still stored, but carries
`payload.quiet = true`; the list endpoint reports it as silenced while the
window is open, and the web bell does not count silenced items. Overnight
windows (22:00 to 07:00) and DST are handled through `zoneinfo`. The module
docstring states it is kept out of `main.py` on purpose.

Settings live in `user_settings` with no migration: keys `quiet_enabled`
(`"1"`/`"0"`), `quiet_start` / `quiet_end` (`"HH:MM"`, 24 h), `quiet_tz` (an
IANA zone name). `KEYS` lists the four keys; `DEFAULTS` is disabled,
`22:00`–`07:00`, `UTC`.

## Entry points

`register_quiet_hours()` registers both routes on the app (tags
`Notifications`); it is called from `main.py` (`register_quiet_hours(app)`).

- `GET /api/v1/notifications/quiet-hours` — `get_quiet()`, permission
  `notification:read`. Returns the stored settings plus `active_now` (from
  `is_quiet_now()`).
- `PUT /api/v1/notifications/quiet-hours` — `put_quiet()`, permission
  `notification:write`, body `QuietHoursBody` (`enabled: bool`, `start`,
  `end`, `tz: str`). Validates with `_HHMM` (both times must match
  `HH:MM` in 24-hour time), rejects `start == end`, and rejects an unknown
  zone via `valid_zone()`; each failure raises `ApiError(400,
  "VALIDATION_ERROR", ...)`. On success it upserts the four keys, writes an
  audit event, re-reads the settings with `read_settings()`, and returns the
  settings plus `active_now`.

Pure helpers (no routes, no I/O):

- `in_window(now_utc, *, start, end, tz)` — true when now, converted to `tz`,
  is in `[start, end)`; an overnight window wraps past midnight. A naive
  `now_utc` is treated as UTC; an unknown zone returns `False`; `start ==
  end` is never quiet. `_minutes()` converts `"HH:MM"` to minutes.
- `valid_zone(name)` — true when `ZoneInfo(name)` constructs.
- `read_settings(conn, tenant_id, user_id)` — reads the four keys and applies
  `DEFAULTS` for missing ones.
- `is_quiet_now(settings, now_utc=None)` — `False` when disabled, otherwise
  `in_window()`.
- `quiet_now(conn, *, tenant_id, user_id, now_utc=None)` — `read_settings()`
  plus `is_quiet_now()`; never raises, returns `False` on any exception.
- `annotate_silenced(conn, tenant_id, user_id, rows, now_utc=None)` — adds
  `silenced=true` to unread rows whose payload has `quiet` set, only while
  the user's window is still open (via `quiet_now()`); read rows are never
  silenced. It mutates the rows in place and returns them.

## What it reads and writes

Reads (all via `read_settings()`, `quiet_now()`, `annotate_silenced()`):

- `user_settings` — `SELECT key, value ... WHERE tenant_id = ? AND user_id =
  ? AND key IN (?, ?, ?, ?)` for the four `KEYS`.
- Notification rows already fetched by the caller — `annotate_silenced()`
  reads each row's `read_at` and parses its `payload` JSON to check `quiet`.

Writes (only `put_quiet()` writes anything):

- `user_settings` — upserts the four keys (`INSERT ... ON CONFLICT (user_id,
  key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at`),
  with `updated_at` from `utc_now()`.
- `audit_events` — `record_audit_event()` with action
  `notification.quiet_hours.update`, actor type `user`, outcome `success`,
  metadata holding the saved `enabled` / `start` / `end` / `tz`.

It never writes to `notifications` itself: creators set `payload.quiet`, and
`annotate_silenced()` only annotates rows in memory. There is no migration
for these settings.

## What calls it

- `main.py` — imports `annotate_silenced` and `register_quiet_hours`;
  `register_quiet_hours(app)` wires the two routes, and `list_notifications()`
  (`GET /api/v1/notifications`) calls `annotate_silenced(conn, tenant_id,
  user_id, rows)` on the fetched rows before returning them.
- `apps/worker/worker/main.py`, `_insert_task_notification()` — imports
  `quiet_now()` and sets `payload["quiet"] = True` when the user is inside
  their window, before inserting the `notifications` row.
- `apps/api/app/services/gmail_token_maintenance.py`,
  `_notify_once_daily()` — imports `quiet_now()` and adds `"quiet": True` to
  the inserted notification's payload when inside the window.
- Web — `apps/web/src/subscriber/QuietHoursPanel.tsx` calls the GET/PUT
  endpoints (`apiFetch("/notifications/quiet-hours")`); `quietHours.ts`
  (`quietWindowValid()`, `browserZone()`) mirrors the window validation and
  defaults the zone to the browser's zone.

## Tests

- `tests/unit/test_quiet_hours_m8.py` — `TestWindowMath` covers
  `in_window()` (same-day window, overnight wrap, `Asia/Damascus` zone,
  DST in `America/New_York`, degenerate inputs) and `is_quiet_now()`
  (disabled is never quiet). `TestQuietHoursApi` covers the routes through
  the real app: 401 without auth, default-off then PUT/GET round-trip,
  validation (400 `VALIDATION_ERROR`, 422 for bad types), isolation between
  users, the audit row from `put_quiet()`, and the end-to-end behaviour —
  `_insert_task_notification()` and `_notify_once_daily()` flag inside the
  window only, `GET /api/v1/notifications` reports `silenced`, switching
  the window off unsilences the same stored rows, and read items are never
  silenced. The tests were read, not run, for this docs-only task; no test
  outcome is claimed here.
- `apps/web/src/subscriber/quietHours.test.tsx` — covers the web side:
  `QuietHoursPanel` rendering, Arabic/English copy keys, and
  `quietWindowValid()` from `quietHours.ts`.

## Related modules (not the same thing)

- `apps/api/app/notification_prefs.py` — per-type notification on/off
  switches (`notification_enabled()`), checked by `_insert_task_notification()`
  before `quiet_now()`; it does not know about quiet windows.
- `apps/api/app/notification_relevance.py` — notification relevance scoring;
  unrelated to quiet hours.
