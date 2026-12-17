# Data safety (v0.1): backup, restore, export, delete

Evidence date 2026-12-04. Everything below was run on a local, throwaway PostgreSQL 16 with pgvector, not on Neon or Render production. In that local run `pgcrypto` and `citext` were stubbed (citext was a plain text domain), so slug case-insensitivity was not exercised.

## Restore rehearsal (`infra/backup/restore_rehearsal.py`)
Dump with `pg_dump -Fc`, restore with `--no-owner --no-privileges` (the same flags as `restore_postgres.sh`), then compare.
Result on the full migrated schema (revision 0037): 55 tables, same row counts, 48 forced-RLS tables, 49 policies, 117 indexes, the audit-immutability trigger and the alembic revision all survived.

**Finding:** `--no-privileges` drops every GRANT, so right after a restore `ai_app_user` (the runtime role) has 0 table grants instead of 218 and the app cannot read anything. `infra/backup/regrant_app_role.sql` re-applies them (same statements as the Render-to-Neon migration) and keeps `audit_events` append-only. `restore_postgres.sh` now runs it when the role exists. Run the rehearsal against any restore target before trusting it:
`ADMIN_URL=... SOURCE_DB=... PG_BIN=... python3 infra/backup/restore_rehearsal.py`.

Not done: a Neon branch rehearsal (needs Neon credentials), measured RPO/RTO on production. Do not claim either.

## Account deletion (`DELETE /api/v1/admin/accounts/{id}`, owner only)
- Before 2026-12-04 the purge always failed on real PostgreSQL (the app role cannot DELETE from `audit_events`) and the route fell back to "disabled": no data was erased.
- Now: all tenant data of the user's solo tenants is deleted. `audit_events` is append-only and is kept. A tenant that has audit rows is kept as a tombstone (`name` and `slug` become `deleted-<id>`, `status` is `deleted`); one without audit rows is deleted.
- In shared tenants the user's personal memory is deleted, rows authored by the user in NOT NULL columns (comments, plan gates, skill runs) are deleted, and nullable approver/reviewer columns are set to NULL, so other members keep their data.
- Audit rows keep `actor_id` (a bare UUID, no foreign key, no longer linked to a user) and `metadata`. `metadata` has no email keys, but free-text fields can hold user-typed text: `reason` (approvals, plan decisions, skill-template reasons), `title` (auto-generated conversation title) and `key` (user preference key). Treat them as possibly personal.
- There is no self-service "delete my account" route in v0.1. Deletion is an owner action.

## Export
- `GET /api/v1/memory/export` (own memory) and the conversation export are the user-facing exports.
- [`scripts/backup_export.py`](dev/scripts/backup_export.md) is for trusted operators only. Neither `--tenant TENANT_UUID` nor `--all-tenants` produces a tenant-shareable archive. The all-tenants archive includes allowlisted personal data. Do not distribute either as a user export.
- The allowlist omits credential tables, tool connection config, document chunks and embeddings, attachment binaries, transient queues, and security telemetry. It also drops certain columns by name. It does not detect or remove secrets or personal information embedded in retained content, such as messages, notes, or audit metadata. A test requires every table to have an export or exclusion decision.
- Use SQLite only for an authorized local rehearsal, not as a production backup source. `APP_ENV` does not enforce that local-only rule for this CLI. Opening an existing database read-only does not promise WAL/SHM side-effect-free access; see [SQLite's read-only WAL requirements](https://sqlite.org/wal.html#readonly).


## Migration safety review
Chain 0001 to 0037, one head, all with downgrade (`scripts/migration_dryrun_check.py`: 0 problems). Verified on real PG16: upgrade head, downgrade to 0030 and back, downgrade to 0007 and back. 0030 to 0037 only add constant-default columns or new tables. 0021 (indexes) and 0024 (UPDATE then SET NOT NULL) take short locks, fine at current size. Revisit before tables get large.

## Retention (what is cleaned up, what is not)
- Soft-deleted conversations are purged after 30 days by the worker sweep (`A30_CONVERSATION_RETENTION_DAYS`), which runs every 6 h (`apps/worker/worker/main.py`: `RETENTION_SWEEP_INTERVAL_SECONDS` default 21600). Since 2026-12-04 the sweep also deletes the chat image blobs (`chat_attachments`, base64 in the database) that only the purged conversation used. Before that they were never deleted. The report now has `attachments_purged`.
- Expired credential and replay rows ARE cleaned up now: the credential sweep (`apps/api/app/services/credential_sweep.py`, `sweep_expired_credentials`) runs in the worker loop every 24 h (`apps/worker/worker/main.py`: `CREDENTIAL_SWEEP_INTERVAL_SECONDS` default 86400) and deletes `refresh_tokens`, `oauth_states`, `idempotency_records`, `email_login_codes` and `password_reset_tokens` whose `expires_at` is older than the 14-day margin (`A30_CREDENTIAL_SWEEP_MARGIN_DAYS`), capped at 5000 rows per table per run. Rows merely expired within the margin, or revoked but unexpired, are left alone. The old line "Not cleaned up by any job (checked 2026-12-04)" was stale once the sweep was wired into the worker loop; corrected 2026-12-05.
- Still not cleaned up by any job: image uploads (`chat_attachments`) that were never attached to a message. The retention sweep deletes only blobs referenced by a purged conversation. They are small, but they grow on a 0.5 GB-class free database. A sweep for them is a candidate for after v0.1.
- `scripts/backup_export.py` exports soft-deleted conversations too (they carry `deleted_at`). That is by design for an owner backup.

## Backup script guard (`scripts/neon_backup.py`)
A dump that `pg_restore -l` cannot list, or that has fewer than 30 table-data entries (`A30_BACKUP_MIN_TABLES`), is now reported as failed instead of "ok", and the plaintext dump is deleted even if encryption fails. A report still proves only that a dump was made; run the restore rehearsal to prove it restores.

## Neon branch restore drill (owner steps, not run: needs the Neon console and key)
Do this on a branch, never on production. Check the Neon console for the free-plan limits on branches and history window first; I have not verified them.
1. Neon console, project, Branches: create a branch from `main` ("restore-drill"). It is a copy-on-write copy; production is untouched.
2. Take a dump of the branch with the weekly script (`NEON_BRANCH` set to the drill branch id) or `pg_dump -Fc` with the branch connection string kept in a local env var, never pasted into chat.
3. Create a second branch ("restore-target") and restore the dump into it with `restore_postgres.sh`, or into a local database with `restore_rehearsal.py`.
4. Run `infra/backup/regrant_app_role.sql` on the target (the runtime role must exist), then compare table row counts with the drill branch.
5. Point a local API (`DATABASE_URL` to the target as `ai_app_user`) at it, sign in with the QA account and open memory and conversations.
6. Delete both drill branches. Record the date, dump size and restore time in `DISASTER_RECOVERY.md`. Do not state an RPO or RTO from this drill alone.
