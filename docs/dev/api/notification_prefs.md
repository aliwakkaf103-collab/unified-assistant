# notification_prefs — per-user notification on/off preferences

- **Source module:** `apps/api/app/notification_prefs.py`
- **Verified against:** main `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25` (2026-12-05); the module is byte-identical at base commit `9f75c92`.

## What it does

The module stores one on/off switch per user, per notification type
(`notification_enabled`). Default is ON: a type with no stored row is
enabled, and unknown types are treated as ON. The five types the platform
creates today are fixed in `NOTIFICATION_TYPES` (`notification_enabled`):
`task`, `gmail_token_maintenance`, `monitor_stuck_tasks`, `monitor_site_down`,
`monitor_backup`. The module is kept out of `main.py` on purpose
(module docstring).

## Routes / entry points

`register_notification_prefs` registers both routes on the FastAPI app and is
called from `main.py` (`register_notification_prefs(app)` at `main.py:5189`):

| Method | Path | Handler | Permission |
| --- | --- | --- | --- |
| GET | `/api/v1/notifications/preferences` | `get_prefs` | `notification:read` |
| PUT | `/api/v1/notifications/preferences` | `put_prefs` | `notification:write` |

- `get_prefs` returns all five types with their enabled state via `_read_all`;
  types with no stored row report `enabled: true`.
- `put_prefs` upserts the supplied types only. The body model
  `NotificationPrefsBody` requires 1–5 entries (`preferences: dict[str, bool]`);
  an unknown type raises `ApiError(400, "VALIDATION_ERROR", ...)` in
  `put_prefs`. A successful PUT returns the full list again via `_read_all`.

## What calls it

- `main.py` — `register_notification_prefs(app)` wires the routes (see above).
- `worker.main._insert_task_notification` — imports `notification_enabled`
  and skips inserting a `task` notification when the user muted that type.
- `app.services.gmail_token_maintenance._notify_once_daily` — imports
  `notification_enabled` and skips the `gmail_token_maintenance` notification
  when muted.
- `app.services.monitors._notify` — imports `notification_enabled` and skips
  the notification when the user muted that monitor type (`monitor_stuck_tasks`,
  `monitor_site_down`, `monitor_backup`).

## What it reads and writes

Table `notification_prefs`, created by migration `0026_notification_prefs`
(primary key `(tenant_id, user_id, notification_type)`; RLS tenant-isolation
policy on the table).

- Reads — `notification_enabled` selects `enabled` for one
  `(tenant_id, user_id, notification_type)` row; `_read_all` selects
  `notification_type, enabled` for all of a user's rows and fills in `True`
  for the types with no row.
- Writes — `put_prefs` upserts one row per supplied type
  (`INSERT ... ON CONFLICT (tenant_id, user_id, notification_type) DO UPDATE`,
  storing `enabled` as `1`/`0` plus `updated_at`) and then calls
  `record_audit_event` with action `notification.prefs.update`,
  `actor_type="user"`, `resource_type="notification_prefs"`, and the new
  preferences in `metadata`.
- No other tables are touched by this module. It does not insert into
  `notifications` itself; the callers above do that only when
  `notification_enabled` returns true.

## Tests

`tests/unit/test_notification_prefs_p04.py` (6 tests, via the live app and
`TestClient`):

- `test_requires_auth` — GET and PUT return 401 without auth.
- `test_default_all_on_then_put_and_get` — all five types default ON; PUT
  `{"task": false}` then GET shows only `task` off; repeated PUT is idempotent
  and re-enabling works.
- `test_validation` — unknown type → 400 `VALIDATION_ERROR`; empty
  `preferences`, non-bool value, or missing body → 422.
- `test_isolated_between_users_and_tenants` — muting a type for one user does
  not affect another user.
- `test_put_writes_audit_with_allowed_actor_type` — PUT writes an
  `audit_events` row with `actor_type="user"` and action
  `notification.prefs.update`.
- `test_creators_respect_preferences` — after muting `task` and
  `gmail_token_maintenance`, `_insert_task_notification` inserts nothing and
  `_notify_once_daily` returns false.

`tests/unit/test_notification_prefs_monitors_m8.py` (3 tests):

- `test_types_listed_default_on` — the three monitor types are in
  `NOTIFICATION_TYPES` and default ON.
- `test_mute_one_per_user_only` — muting `monitor_site_down` for one user
  leaves `monitor_stuck_tasks` on for that user and `monitor_site_down` on
  for another user.
- `test_all_types_fit_in_one_put` — all five types can be set in a single PUT;
  an unknown type still returns 400.

No other test file names this module (checked the `tests/unit`, `tests/integration`,
`tests/security`, and `tests/load` listings on current main).
