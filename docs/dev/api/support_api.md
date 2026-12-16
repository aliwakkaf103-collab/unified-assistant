# support_api — Support contact endpoint

Developer page for `apps/api/app/support_api.py` (P17).
Base commit `9f75c92`; source read from current main `8e3e5e4` on
2026-12-05 — the module is byte-identical at both commits.
All paths are relative to the platform root
(`01_Projects/A30_AI_Executive/Implementation/AI-Platform`).

## What the module does

One read-only endpoint: it serves the support email address and the
support WhatsApp number to a signed-in user, so the in-app Help &
Support screen can show them. The values are never hardcoded in the
source (the repo is public); they come from environment variables.
`register_support_contact()` registers the route; `support_contact()`
is the handler.

## Routes / entry points

| Route | Handler | Auth |
| --- | --- | --- |
| `GET /api/v1/support-contact` | `support_contact()` (inside `register_support_contact()`) | Signed-in session required (`get_current_context`) |

`support_contact()` returns `ok_response()` with
`{"email": ..., "whatsapp": ...}` — each value is the matching
environment variable or `null` when unset
(`os.environ.get("SUPPORT_EMAIL") or None`,
`os.environ.get("SUPPORT_WHATSAPP") or None`). There is no fallback
to a hardcoded or invented contact. The route is tagged `Support`
and carries the summary "Support email/WhatsApp from env vars,
signed-in users".

Registration: `apps/api/app/main.py` imports the module
(`from app.support_api import register_support_contact`) and calls
`register_support_contact(app)` at startup.

## What calls it

- The web Help & Support screen: `apps/web/src/screens/GuideScreens.tsx`,
  `SupportScreen()` fetches `"/support-contact"` on mount and renders
  a `mailto:` link for the email and a `https://wa.me/` link for the
  WhatsApp number, only for values that are set; when both are unset
  it shows the "unavailable" message.
- Any signed-in client can also call it directly with a session token
  (see `docs/SUPPORT_CONTACT_SETUP.md` for the `curl` form).

## What it reads and writes

Reads:

- Environment variables `SUPPORT_EMAIL` and `SUPPORT_WHATSAPP`,
  read at request time by `support_contact()` via `os.environ.get`.
  The values live in the Render dashboard (API service), not in the
  repo — `render.yaml` declares no such keys and they are absent from
  `.env.example` (per `docs/SUPPORT_CONTACT_SETUP.md`).
- Authentication state only: `support_contact()` depends on
  `get_current_context()` (`apps/api/app/deps.py`), which resolves
  the bearer token or session cookie, decodes it
  (`decode_access_token`), and raises `ApiError(401, "UNAUTHENTICATED", ...)`
  when there is no token, the token is invalid/expired, or the claims
  lack a user and tenant id. It does not read the database itself —
  `get_current_context()` does the membership lookup; the handler
  only receives the resulting `TenantContext` and never uses it.

Writes: none. The handler performs no database write, no file write,
and no outbound call. The response envelope comes from
`ok_response()` (`apps/api/app/envelope.py`), which wraps the data
as `{"data": ..., "meta": {"request_id": ..., "schema_version": ...}}`.

## Who may call it

Any signed-in user, not only the owner. `support_contact()` is
guarded only by `get_current_context()` — there is no owner or role
check in this module. Anonymous callers get 401
(`get_current_context()` raises `ApiError(401, ...)` with no token).
This is pinned by `test_member_session_gets_200_with_only_the_two_fields`
(see Tests).

Known drift (not fixed here — different file): `openapi.yaml`
still summarises `GET /api/v1/support-contact` as "owner session
only", though the code serves any signed-in user. The module's own
summary ("signed-in users") is the correct one.

## Tests

- `tests/unit/test_support_contact_p17.py` —
  `test_unauthenticated_is_401` (anonymous call gets 401),
  `test_owner_gets_env_values` (signed-in call returns the env values),
  `test_unset_env_returns_nulls` (unset variables come back as null).
- `tests/security/test_support_contact_authz_b7.py` —
  `test_member_session_gets_200_with_only_the_two_fields` (a tenant
  member, not the owner, gets 200 with only `email` and `whatsapp`),
  `test_owner_session_still_gets_200`,
  `test_anonymous_is_401`.

No other test file names this module: the `tests/unit`,
`tests/integration`, and `tests/security` listings on main contain no
other `support` test file, and `tests/test_platform.py` does not
mention it. The tests were read, not run here — no test run is
claimed.

## Related docs

- `docs/SUPPORT_CONTACT_SETUP.md` — owner setup: the env vars, how
  to change them, and how to verify; its review notes cite the same
  functions.
- `docs/handover/SUPPORT_QUICK_CARD.md` — one-page owner card.
