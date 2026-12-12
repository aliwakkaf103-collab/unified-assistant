# Server analytics (`apps/api/app/analytics.py`)

PostHog wiring for the API: a server-side event sender plus a privacy
scrubber for the events PostHog auto-captures. The module defines no HTTP
routes and touches no database; it only talks to PostHog. Source:
`apps/api/app/analytics.py` (66 lines, base `9f75c92`, verified against
current main `8e3e5e4`).

## What the module does

At import time the module reads `POSTHOG_PROJECT_TOKEN` and `POSTHOG_HOST`
(default `https://us.i.posthog.com`) from the environment and, when a token
is set, creates a `posthog_client` (`Posthog`, with
`enable_exception_autocapture=True`, `before_send=scrub_event` and
`disable_geoip=True`) and exports `PosthogASGIMiddleware` from
`posthog.integrations.asgi`. If client creation fails, it logs a warning and
analytics stays disabled (`posthog_client` remains `None`). If no token is
set and `APP_ENV` is not `production`, it logs a warning that events will be
missed. Both environment variables are documented in `.env.example`
(`POSTHOG_PROJECT_TOKEN`, `POSTHOG_HOST`); the dependency is pinned as
`posthog~=8.0` in `requirements.txt`.

## Public functions

- `scrub_event(msg)` — the PostHog `before_send` hook. It drops the
  `$ip`, `$exception_values` and `$raw_user_agent` properties, strips query
  strings and fragments from `$current_url` and `$request_path`, and blanks
  the `value` of every entry in `$exception_list` (exception types, stack
  frames and function names are kept). Messages without a `properties` dict
  pass through unchanged.
- `capture_event(event, distinct_id, properties=None)` — sends one
  server-side event via `posthog_client.capture`. It is a no-op when the
  client is `None` (no token configured) or `distinct_id` is empty, and it
  swallows capture failures with a warning log, so analytics can never fail
  a request.

## Routes and entry points

The module itself defines no routes. Its pieces are wired in by
`apps/api/app/main.py`:

- `GET /api/v1/analytics/config` (`public_analytics_config`, `main.py:431`)
  returns `{"enabled": bool(project_token), "project_token": ..., "host":
  posthog_host}` — the public browser-analytics configuration. The project
  token is a public ingestion key intended for browser SDKs.
- `PosthogASGIMiddleware` is added to the app (`main.py:254-255`) when both
  `posthog_client` and `PosthogASGIMiddleware` are not `None`, so PostHog
  auto-captures requests and exceptions (scrubbed by `scrub_event`).
- On shutdown, the `lifespan` handler flushes the client
  (`main.py:228-232`); a flush failure is logged as `posthog.flush_failed`
  and does not fail shutdown.

## What calls it

Only `apps/api/app/main.py` and `apps/worker/worker/main.py` import from it
(a grep over all `apps/api/app/*.py` files on current main finds no other
importer; the worker imports `capture_event` from `app.analytics`,
`worker/main.py:19`).

`capture_event` call sites in `main.py`:

| Event | Caller (in `main.py`) |
| --- | --- |
| `user_registered` | `register_account` (`:736`, route `POST /api/v1/auth/register`) |
| `user_logged_in` | `_issue_session` (`:1156`, used by the login flows) |
| `user_password_reset` | `confirm_password_reset` (`:1522`, route `POST /api/v1/auth/password-reset/confirm`) |
| `agent_instance_created` | `create_agent_instance` (`:2439`, route `POST /api/v1/agents/instances`) |
| `task_created` | `create_task` (`:2622`, route `POST /api/v1/tasks`) |

`capture_event` call sites in `worker/main.py` (`:421`, `:461`, `:558`,
`:646`): `task_completed` (with `task_type`, `cost_usd`, `tokens_used`),
`task_failed` (with `task_type`, `failure_class`, `attempt_count`) and
`task_{aborted_status}` for aborted tasks. Properties deliberately omit the
task title.

## What it reads and writes

- Reads: environment variables only — `POSTHOG_PROJECT_TOKEN`,
  `POSTHOG_HOST`, `APP_ENV`. No database reads, no file reads.
- Writes: event payloads to the configured PostHog host via the `posthog`
  client. No database writes, no local files. The module never stores
  events locally.

## Tests

- `tests/unit/test_privacy_b7.py` imports `scrub_event` directly from
  `app.analytics` (`:9`) and covers it with two tests:
  `test_scrub_event_drops_ip_query_and_exception_text` (IP, query strings,
  fragments and exception text are removed; other properties kept) and
  `test_scrub_event_tolerates_odd_shapes` (missing `properties`, `None`
  `$exception_list`).
- `tests/unit/test_platform.py::test_06_posthog_auth_and_task_lifecycle_events`
  (`:173`) patches `app.main.capture_event` and asserts the API emits
  `user_registered`, `user_logged_in` and `task_created`, and patches
  `worker.main.capture_event` and asserts exactly one `task_completed`
  with `task_type` `research` and no `title` property. It patches
  `capture_event`, so it does not exercise the PostHog send path.
- `tests/unit/test_no_posthog_key_material_b134.py` checks that no PostHog
  project key is committed to the repo; it does not import this module.
- No test file is named for this module, and no test covers
  `capture_event`'s real send path or the module-level PostHog client
  initialisation (token present vs absent, `POSTHOG_HOST` default,
  initialisation failure) — those paths are untested as of the verified
  HEAD.
