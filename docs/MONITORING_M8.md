# Monitoring (M8)

Watchers only read and notify. They never change a task. In-app notifications only.

- Operator watchers (env): stuck tasks, backup status, `A30_MONITOR_URLS`. Run only when `A30_MONITORS_ENABLED` is on (worker, every `A30_MONITORS_INTERVAL_SECONDS`, default 900).
- Authorized site monitors (per tenant, table `monitors`, migration 0045): `GET/POST /api/v1/monitors`, `PATCH/DELETE /api/v1/monitors/{id}`. Create, change and delete need `automation:control` (owner/admin). Listing needs `notification:read`.
  - `kind` is `site`, target is an http(s) URL without credentials, checked with the public-address guard (no private, loopback, link-local or metadata hosts). Refused targets return 403 `FETCH_BLOCKED`.
  - Interval 15 to 1440 minutes. At most `A30_MONITORS_MAX_PER_TENANT` (default 10) per tenant, then 409 `QUOTA_EXCEEDED`.
  - A down or 5xx result notifies the tenant's owners once per 6-hour bucket (type `monitor_site_down`, respects per-type prefs and quiet hours).
- Existing and unchanged: quiet hours, per-type preferences, relevance report (`/api/v1/notifications/relevance`), budget warning.
- Not built yet: per-type digest, snooze, one-tap mute from `suggest_mute` in the UI, a UI for monitors.
- Status: built and tested on SQLite; see CHANGELOG for what is live.
