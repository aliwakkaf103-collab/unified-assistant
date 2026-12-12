# mail_inbound_summary — inbound-safe mail summary (G10)

Developer page for `apps/api/app/services/mail_inbound_summary.py`
(105 lines at base commit `35575ad`).

## What it does

Lists metadata-only summaries of the newest inbox messages through the
owner's Gmail connection, read-only. "Inbound-safe" means: headers only
(`From` / `Subject` / `Date`), never message bodies, never any write, and
every failure mode degrades to an empty list with a logged reason, so
callers can treat "no connection" and "fetch failed" identically
(module docstring).

## Entry points

| Function | What it does |
| --- | --- |
| `list_recent_subjects(conn, *, max_results=10)` | Public entry point. Returns a list of `{id, from, subject, date}` dicts for the newest inbox messages. Never raises: returns `[]` when there is no token, the listing call fails, or every per-message fetch fails. A missing subject is reported as `"(no subject)"`. |
| `_inbound_connection_token(conn)` | Internal. Returns a live access token for a Google connection holding the `gmail.readonly` scope, or `None`. |
| `_get_json(token, url)` | Internal. One authenticated `GET` to the Gmail API (15 s timeout); returns the parsed JSON dict, or `None` on any failure (logs the failure with the URL minus its query string). |

## How `list_recent_subjects` works

1. Gets a token from `_inbound_connection_token`.
2. Lists messages with `GET {GMAIL_LIST_URL}?maxResults=<n>&labelIds=INBOX`
   (`GMAIL_LIST_URL` is `https://gmail.googleapis.com/gmail/v1/users/me/messages`).
3. For each message id (at most `max_results`), fetches
   `GET {GMAIL_LIST_URL}/{id}?format=metadata&metadataHeaders=From&metadataHeaders=Subject&metadataHeaders=Date`
   (`_METADATA_HEADERS = ["From", "Subject", "Date"]`).
4. Builds one `{id, from, subject, date}` dict per message from the
   returned `payload.headers`. A per-message fetch that fails is skipped
   (`continue`); the rest are still returned.

## How `_inbound_connection_token` works

1. Queries `oauth_tokens` for the newest non-revoked `provider = 'google'`
   row whose `scopes` contain `gmail.readonly`
   (`CAST(ot.scopes AS TEXT) LIKE '%gmail.readonly%'`, `ORDER BY created_at DESC LIMIT 1`).
   A lookup failure is logged and returns `None`.
2. If the row's `expires_at` is past (`is_past` from `app.helpers`) and a
   refresh token is stored, refreshes via `_refresh_gmail_token` from
   `app.services.transactional_mail`; if there is no refresh token, returns
   `None`.
3. Otherwise decrypts the stored access token with `decrypt_secret` from
   `app.services.crypto_vault`; a decrypt failure returns `None`.

## Callers

No caller was found in the files checked at base `35575ad`:
`apps/api/app/main.py` (no occurrence of `mail_inbound_summary`,
`list_recent_subjects`, or `inbound`),
`apps/api/app/digest_api.py`, `apps/api/app/email.py`,
`apps/api/app/share_summary.py`, `apps/api/app/notification_relevance.py`,
`apps/api/app/services/security_digest.py`,
`apps/api/app/services/gmail_token_maintenance.py`,
`apps/api/app/services/calendar_readonly.py`.
See Review notes: an exhaustive repo-wide search was not possible
(GitHub code-search API rate-limited), so an unlisted caller elsewhere
cannot be ruled out.

## What it reads

- `oauth_tokens` table: `id`, `access_token_enc`, `refresh_token_enc`,
  `expires_at` for the owner's Google connection
  (`_inbound_connection_token`).
- Gmail API, read-only scope `https://www.googleapis.com/auth/gmail.readonly`
  (`GMAIL_READONLY_SCOPE`): message listing (`labelIds=INBOX`) and per-message
  metadata (`format=metadata`, headers `From`/`Subject`/`Date` only)
  (`list_recent_subjects`, `_get_json`).

## What it writes

Nothing. No database writes, no Gmail writes, no state changes. The only
side effect is logging (`logger = logging.getLogger("a30.mail.inbound")`):
token-lookup failures, Gmail `GET` failures, via `_get_json` and
`_inbound_connection_token`.

## Dependencies

- `app.services.crypto_vault.decrypt_secret` — decrypts the stored access
  token (`crypto_vault.py:23`, verified present at base `35575ad`).
- `app.services.transactional_mail._refresh_gmail_token` — exchanges the
  stored refresh token for a fresh access token
  (`transactional_mail.py:46`, verified present at base `35575ad`).
- `app.helpers.is_past` — expiry check (`helpers.py:17`, verified present
  at base `35575ad`).
- Standard library only otherwise: `json`, `logging`, `urllib.parse`,
  `urllib.request`.

## Tests

`tests/unit/test_mail_inbound_summary.py` (read, not run — no test result
is claimed). Four tests, all mocking `_inbound_connection_token` and
`urllib.request.urlopen`:

| Test | Covers |
| --- | --- |
| `test_no_connection_returns_empty` | `list_recent_subjects` returns `[]` when `_inbound_connection_token` returns `None`. |
| `test_summaries_are_metadata_only` | `list_recent_subjects` returns `[{id, from, subject, date}]`; asserts `format=metadata` is requested and `format=full`/`format=raw` never are; a body present in the mocked upstream payload is never read. |
| `test_api_failure_returns_empty` | `list_recent_subjects` returns `[]` when `urlopen` raises `OSError`. |
| `test_listing_is_inbox_only_get` | The listing call is a `GET` with `labelIds=INBOX` and `maxResults=5` when called with `max_results=5`. |
