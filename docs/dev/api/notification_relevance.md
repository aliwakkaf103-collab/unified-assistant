# notification_relevance — notification read-rate measurement (M8)

Source module: `apps/api/app/notification_relevance.py` (81 lines).
Verified against current main `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25`;
the file is byte-identical at the batch base commit `9f75c92`.
Introduced by commit `5256d1db` ("feat(notifications): M8 relevance measurement").

## What it does

`compute_relevance` answers, per notification type, whether that type is worth
sending: for each type over the last N days it counts sent, read, ignored
(still unread after `IGNORE_AFTER_HOURS` = 24 hours) and pending (unread but
still younger than 24 hours), and derives a read rate and a median time to
read. `compute_relevance` is a pure function of its input rows, so it is easy
to test. `suggest_mute` is advice only: it is true when a type has at least
`MIN_SETTLED_FOR_ADVICE` = 10 settled samples and a read rate below
`MUTE_BELOW_READ_RATE` = 0.10. Nothing is muted automatically — the module
has no write path at all.

## Entry point

`register_notification_relevance` registers one route:

- `GET /api/v1/notifications/relevance` — handler `get_relevance`, summary
  "Read rate per notification type", tag `Notifications`.

`get_relevance` takes a `days` query parameter (default 30, `ge=1`, `le=365`;
out of range returns 422) and requires the `notification:read` permission via
`require_perm("notification:read")` from `app.deps`.

## What calls it

- `app/main.py` imports `register_notification_relevance` (line 179) and calls
  it with the FastAPI app (line 5192) at startup, so the route is live on the
  API.
- Web: `apps/web/src/subscriber/NotificationRelevancePanel.tsx` fetches
  `/notifications/relevance` and renders the per-type counts, read rate and
  the mute hint as a read-only panel (no buttons or inputs).

## What it reads and writes

Reads — `get_relevance` opens a tenant-scoped session with `db_session`
(from `app.db`) and selects from the `notifications` table:

```sql
SELECT notification_type, created_at, read_at FROM notifications
WHERE tenant_id = ? AND user_id = ? ORDER BY created_at DESC LIMIT 5000
```

scoped to the caller's tenant (`ctx.tenant_id`) and user (`ctx.user_id`).
Rows older than the requested window are filtered out in Python
(`_dt(r["created_at"]) >= since`). `_dt` parses ISO timestamps (treating
naive values as UTC) and returns `None` for unparseable values, so rows with
an unreadable `created_at` are skipped by `compute_relevance` and rows with
an unreadable `read_at` count as unread. Read latencies are clamped at zero
(`max(0.0, ...)`), so a `read_at` earlier than `created_at` contributes 0
minutes rather than a negative value.

Writes — none. The module performs no INSERT, UPDATE or DELETE and needs no
migration (stated in its module docstring).

Response — `get_relevance` returns `ok_response` (from `app.envelope`) with
`{"days": days, "ignore_after_hours": 24, "items": [...]}`. Each item from
`compute_relevance` carries: `type`, `sent`, `read`, `ignored`, `pending`,
`read_rate` (`read / (read + ignored)`, rounded to 3 decimals, `null` when
nothing is settled), `median_minutes_to_read` (median of the read latencies
in minutes, rounded to 1 decimal, `null` when nothing was read), and
`suggest_mute`. Items are sorted by type name.

## Tests

- `tests/unit/test_notification_relevance_m8.py` (identical at base `9f75c92`):
  - `TestMaths` covers `compute_relevance` directly: counts, read rate and
    median (`test_counts_rate_and_median`); young unread rows are pending,
    not ignored (`test_young_unread_is_pending_not_ignored`); the mute
    advice needs at least 10 settled samples and a low rate
    (`test_mute_advice_needs_enough_settled_and_low_rate`); empty input and
    unparseable rows (`test_empty_and_bad_rows`).
  - `TestEndpoint` covers `get_relevance` through the app: unauthenticated
    requests get 401 (`test_requires_auth`); per-user scoping, the 30-day
    window, the `days=365` widening and `days=0` returning 422
    (`test_per_user_window_and_validation`).
- `apps/web/src/subscriber/notificationRelevance.test.tsx` covers the
  `NotificationRelevancePanel` rendering (rate, counts, advice-only hint,
  read-only, empty state, ar/en copy). It does not exercise this module's
  Python code.
- No other test file names this module (checked the repo file tree at current
  main). The tests were read, not executed, in this environment.
