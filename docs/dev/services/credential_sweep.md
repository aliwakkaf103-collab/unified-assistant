# Credential sweep (`apps/api/app/services/credential_sweep.py`)

Conservative deletion of long-expired credential and replay rows. One
file, 53 lines. Verified against main `0ac4617a` (2026-12-05).

## What it does

`sweep_expired_credentials(dry_run=True, margin_days=MARGIN_DAYS)`
(`credential_sweep.py:38`) deletes rows whose `expires_at` is older than
the safety margin — default 14 days, from
`A30_CREDENTIAL_SWEEP_MARGIN_DAYS` (`credential_sweep.py:20`, clamped to
at least 1). The margin keeps anything that can still be used, retried,
or investigated right after expiry: used/revoked-but-unexpired rows stay,
because refresh-token reuse detection reads them (module docstring).

Tables (`credential_sweep.py:22-23`):

| Table group | Tables | Scope |
|---|---|---|
| `TENANT_TABLES` | `refresh_tokens`, `oauth_states`, `idempotency_records` | Tenant RLS; swept per tenant inside a tenant-scoped session. |
| `GLOBAL_TABLES` | `email_login_codes`, `password_reset_tokens` | No RLS; swept once. |

Each delete is capped at `BATCH_LIMIT = 5000` rows per run
(`credential_sweep.py:21`) via `DELETE ... WHERE id IN (SELECT id ...
LIMIT 5000)` (`credential_sweep.py:31`), so a first run on a big table
cannot hold a long lock; subsequent runs chip away. `dry_run=True` (the
default) only counts, capping the reported count at the same limit.

The return value is a report dict: `{"dry_run", "margin_days", "cutoff",
"deleted": {table: n}, "total"}` (`credential_sweep.py:41-52`).

## What calls it

The worker loop calls it through `run_credential_sweep_safely`
(`apps/worker/worker/main.py:892`) every
`A30_CREDENTIAL_SWEEP_INTERVAL_SECONDS` (default 86400). See
[worker/main.md](../worker/main.md).
