# Expired credential sweep

The worker loop (`apps/worker/worker/main.py`, `run_credential_sweep_safely`) runs `apps/api/app/services/credential_sweep.py` once a day (`A30_CREDENTIAL_SWEEP_INTERVAL_SECONDS`, default 86400), first run at worker start.

- Deletes only rows whose `expires_at` is more than 14 days in the past (`A30_CREDENTIAL_SWEEP_MARGIN_DAYS`, minimum 1).
- Tables: `refresh_tokens`, `oauth_states`, `idempotency_records` (swept per tenant, RLS), `email_login_codes`, `password_reset_tokens`.
- Rows that are used or revoked but not yet expired are kept: refresh-token reuse detection reads them.
- At most 5000 rows per table per tenant per run (`email_login_codes` and `password_reset_tokens`: 5000 per table per run).
- Failures are logged as `worker.credential_sweep_failed` and never stop the worker. A run logs `worker.credential_sweep` with the total.
- Verified on PostgreSQL 16 (`tests/integration/test_credential_sweep_pg.py`) and on SQLite (`tests/unit/test_credential_sweep_b7.py`). The per-tenant sweep runs as the restricted `ai_app_user` role; the two global tables are swept as the connecting database role.
