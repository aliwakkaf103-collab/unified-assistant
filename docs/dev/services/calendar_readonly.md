# calendar_readonly — read-only Google Calendar fetch (G07 spike)

Source: `apps/api/app/services/calendar_readonly.py` (base `35575ad`).
Related spike doc: `../../../../../../../03_Archive/A30_AI_Executive/docs-history/CALENDAR_READONLY_SPIKE.md`.

## What it does

A small probe module that fetches the owner's primary Google Calendar over
the existing OAuth vault. It is read-only by design: it never writes to
Google Calendar. Both public functions degrade to an empty result with a
logged reason instead of raising, so callers can treat "no calendar" and
"calendar failed" the same way.

## Entry points

- `calendar_connection_token(conn)` — returns the access token of a live
  `google` connection whose stored scopes include `calendar.readonly`
  (`CALENDAR_READONLY_SCOPE`), or `None`. It selects the newest
  non-revoked row from `oauth_tokens` (`provider = 'google'`,
  `scopes LIKE '%calendar.readonly%'`). If the token is expired
  (`is_past` from `app.helpers`) and a refresh token is stored, it reuses
  the Gmail refresh path, `_refresh_gmail_token` from
  `app.services.transactional_mail`; if there is no refresh token, or the
  token cannot be decrypted (`decrypt_secret` from
  `app.services.crypto_vault`), it logs the reason and returns `None`.
- `list_upcoming_events(conn, *, hours_ahead=24, max_results=10)` —
  primary-calendar events for the next `hours_ahead` hours, normalized to
  a list of dicts with keys `id`, `summary`, `start`, `end`, `location`.
  Missing summaries fall back to `"(no title)"`; `start`/`end` prefer
  `dateTime` and fall back to `date`. Returns `[]` (never raises) when
  there is no connection or the API call fails. It issues a `GET` to
  `CALENDAR_EVENTS_URL`
  (`https://www.googleapis.com/calendar/v3/calendars/primary/events`) with
  query parameters `timeMin` (`utc_now`), `timeMax`
  (`utc_after(hours=hours_ahead)`), `singleEvents=true`,
  `orderBy=startTime`, `maxResults`, a `Bearer` token header, and a
  15-second timeout (`urllib.request.urlopen`).

## Callers

None in production code at base `35575ad`: the module is a spike, not
wired into chat, sync, or any UI (see Review notes). Its only known
consumer is its unit test. The intended future caller, per
`../../../../../../../03_Archive/A30_AI_Executive/docs-history/CALENDAR_READONLY_SPIKE.md`, is chat grounding for "my day" answers
via `list_upcoming_events` — not built yet.

## What it reads and writes

Reads:

- `oauth_tokens` — encrypted access/refresh tokens, expiry, and scopes
  for the `google` provider (`calendar_connection_token`).
- Google Calendar API — primary-calendar events, read-only
  (`list_upcoming_events`).
- Environment — `GOOGLE_OAUTH_CLIENT_ID` / `GOOGLE_OAUTH_CLIENT_SECRET`,
  only inside the reused `_refresh_gmail_token` refresh path.

Writes:

- Nothing to Google Calendar — no create, update, or delete call exists
  in the module.
- One indirect write: when a token refresh succeeds,
  `_refresh_gmail_token` persists the fresh access token in
  `oauth_tokens` (`UPDATE ... SET access_token_enc, expires_at,
  rotated_at`). The module itself issues no `INSERT`/`UPDATE`/`DELETE`.

## Tests that cover it

`tests/unit/test_calendar_readonly_spike.py`
(`TestCalendarReadonlySpike`, 4 tests, read only — not run in this task):

- `test_no_connection_returns_empty` — `list_upcoming_events` returns
  `[]` when `calendar_connection_token` returns `None`.
- `test_events_normalized` — two mocked events normalize to `id`,
  `summary`, `start`, `end`, `location`; missing summary falls back to
  `"(no title)"`, all-day events use the `date` value.
- `test_api_error_returns_empty` — a mocked `urlopen` failure returns `[]`.
- `test_query_is_readonly_get_with_time_bounds` — the request is a `GET`
  whose URL carries `timeMin=`, `timeMax=`, and `singleEvents=true`.

No test covers `calendar_connection_token` itself (token lookup, expiry,
refresh, decrypt failure) — only `list_upcoming_events` with the token
function mocked out.
