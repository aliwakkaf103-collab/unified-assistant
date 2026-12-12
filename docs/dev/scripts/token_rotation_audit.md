# `scripts/token_rotation_audit.py`

Developer page for `scripts/token_rotation_audit.py` (58 lines), read at base commit `0ac4617a`. Read-only audit of token age (task I07). It reports ids and counts and never prints a token value.

## What it does

`audit(conn, *, now=None, oauth_max_age_days=90, connection_max_age_days=180)` (line 27) runs three queries and returns ids, counts and a `clean` flag:

| Finding | Condition (lines 35 to 39) |
|---|---|
| `refresh_expired_not_revoked` | `refresh_tokens` with `revoked_at IS NULL` and `expires_at` before now |
| `oauth_never_rotated_old` | `oauth_tokens` not revoked where `COALESCE(rotated_at, created_at)` is older than 90 days |
| `connections_not_rotated_old` | `tool_connections` with `status = 'active'` where `COALESCE(last_rotated_at, created_at)` is older than 180 days |

`main()` (line 45) opens `get_connection()` from `app.db`, prints the counts, or the full result with `--json`, and exits 0 when clean, else 1.

The docstring also lists "refresh tokens active far longer than the TTL allows". No query for that exists in `audit()`; only the expired-not-revoked case is checked.

## Inputs and effects

Needs the database that `app.db.get_connection()` points at (`DATABASE_URL`). Read-only SELECTs.

## Who calls it

Nobody. Named in `../../../../../../../03_Archive/A30_AI_Executive/docs-history/PG_SWEEP_WAVE15_2026-12-05.md`. Tests: `tests/unit/test_token_rotation_audit_i07.py` (cases not read).

## Not verified

Not run against a live database. The 90 and 180 day limits are defaults in the signature; no document was found that sets them as policy.
