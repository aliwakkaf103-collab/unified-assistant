# conversation_retention — retention sweep for soft-deleted conversations

Source: `apps/api/app/services/conversation_retention.py` (110 lines), base commit `35575ad`.
Related: S25 soft-delete; W24 pin/unpin lives in `apps/api/app/main.py`, not here.

## What it does

`sweep_soft_deleted_conversations()` hard-purges conversations that were
soft-deleted more than `RETENTION_DAYS` ago (default 30 days). A soft-deleted
conversation keeps its rows for the retention window, then the sweep deletes
them permanently. With `dry_run=True` (the default) it only counts what would
be purged and touches no rows.

Purge order inside `sweep_soft_deleted_conversations()` (per conversation,
because `messages.conversation_id` is `ON DELETE RESTRICT`):

1. Read the conversation's messages and collect image attachment ids with
   `_image_ids()` (parses `messages.attachments` JSON via
   `parse_json_field()` from `app.helpers`; only entries with
   `type == "image"` and an `attachment_id`).
2. `DELETE FROM messages` for the conversation.
3. `DELETE FROM conversation_reads` for the conversation.
4. `DELETE FROM conversations` for the conversation.
5. For each image id from step 1, delete the row from `chat_attachments`
   only if `_still_referenced()` says no remaining message references it
   (substring `LIKE` match over `CAST(attachments AS TEXT)`).

The cutoff is `now (UTC) − retention_days`, formatted as ISO with a `Z`
suffix. The sweep iterates every tenant (`_tenant_ids()` reads
`SELECT id FROM tenants`) and opens one `db_session(tenant_id=tid)` per
tenant. The report is a dict: `dry_run`, `retention_days`, `cutoff`,
per-tenant `tenants[tid] = {conversations, messages, attachments}`, plus
totals `purged` and `messages_purged`. In dry-run mode the message count
comes from a `COUNT(*)` query and `attachments` stays 0 (no attachment
accounting is done in dry-run mode).

## Entry points

- `sweep_soft_deleted_conversations(*, dry_run: bool = True, retention_days: int = RETENTION_DAYS) -> dict`
  (`conversation_retention.py:47`). The only public function in the module.
- `register_conversation_retention(app, *, require_tier, ok_response)`
  (`conversation_retention.py:97`) registers the manual endpoint below.
  Called from `app/main.py:5287`.
- `POST /api/v1/admin/retention/sweep` — `admin_retention_sweep()`
  (`conversation_retention.py:99`). Query params: `dry_run` (default
  `true`), `retention_days` (default `RETENTION_DAYS`, `ge=1`, `le=3650`).
  Guarded twice: `Depends(require_tier("super_admin"))`, then the caller's
  email must be in `allowed_emails()` from `app.lockdown`, else
  `ApiError(403, "POLICY_DENIED", "Owner account only")`. Returns the sweep
  report via `ok_response()`.

## Callers

- Worker loop — `run_retention_sweep_safely()` in
  `apps/worker/worker/main.py:877` imports
  `sweep_soft_deleted_conversations` and calls it with `dry_run=False`.
  It runs on loop start and then every
  `RETENTION_SWEEP_INTERVAL_SECONDS` (env
  `A30_RETENTION_SWEEP_INTERVAL_SECONDS`, default `21600` = 6 hours;
  `main.py:874`, loop check at `main.py:1009`). It never raises (except
  `KeyboardInterrupt`/`SystemExit`, which are re-raised); failures are
  logged as `worker.conversation_retention_failed`, successes as
  `worker.conversation_retention` with `purged` and `messages_purged`.
- Owner endpoint — `POST /api/v1/admin/retention/sweep` (above), for
  manual trigger and verification.
- Producer of the rows it purges — `delete_conversation()` in
  `app/main.py:3729` (`DELETE /api/v1/conversations/{conversation_id}`)
  soft-deletes by setting `deleted_at`; until the sweep runs, the
  conversation is hidden from read paths by `deleted_at IS NULL` filters.

No other caller was found at base `35575ad`: `sweep_soft_deleted_conversations`
is referenced only in this module, in `apps/worker/worker/main.py`, and in
the test file below (GitHub code search was rate-limited at check time, so
this is based on the files fetched, not a repo-wide search — see Review
notes).

## Configuration

- `A30_CONVERSATION_RETENTION_DAYS` (default `"30"`) —
  `RETENTION_DAYS` (`conversation_retention.py:22`). Also the default for
  the endpoint's `retention_days` query param.
- `A30_RETENTION_SWEEP_INTERVAL_SECONDS` (default `"21600"`) — worker
  sweep interval (`apps/worker/worker/main.py:874`).

## What it reads and writes

Reads (all via `db_session()` from `app.db`):

- `tenants` — ids, via `_tenant_ids()`.
- `conversations` — `id` where `tenant_id = ? AND deleted_at IS NOT NULL
  AND deleted_at < ?` (the cutoff).
- `messages.attachments` — per purged conversation, to find image ids.
- `messages` — `COUNT(*)` in dry-run mode; `LIKE` probe in
  `_still_referenced()`.
- `users.email` — in `admin_retention_sweep()`, to check the owner
  allowlist.

Writes (only when `dry_run=False`):

- `DELETE FROM messages`, `DELETE FROM conversation_reads`,
  `DELETE FROM conversations` (per purged conversation).
- `DELETE FROM chat_attachments` — only rows whose image id is no longer
  referenced by any remaining message in the tenant.

It writes nothing else: no audit event, no outbox row, no file. In dry-run
mode it writes nothing at all.

## Tests that cover it

`tests/unit/test_conv_pin_retention_s25_w24.py` (class
`TestConvPinRetention`, SQLite temp DB, `init_db()` in `setUpClass`).
Tests were read, not run; no test result is claimed.

- `test_03_soft_delete_hides_conversation_but_keeps_rows` — DELETE hides
  the conversation from list/messages/pin (404s) while the row survives
  with `deleted_at` set (exercises the producer, `delete_conversation()`).
- `test_04_sweep_dry_run_counts_but_keeps` — backdates `deleted_at` 40
  days, calls `sweep_soft_deleted_conversations(dry_run=True)`, asserts
  `report["dry_run"]` and `report["purged"] >= 1`, and that the row still
  exists.
- `test_05_sweep_purges_old_and_keeps_recent` — inserts a second
  conversation soft-deleted "now", calls the sweep with `dry_run=False`,
  asserts the 40-day-old conversation is gone and the recent one is kept.
- `test_06_owner_endpoint_gate` — unauthenticated
  `POST /api/v1/admin/retention/sweep` returns 401/403; the owner session
  with `dry_run=true` returns 200 with `data.dry_run` true.
- `test_01_pin_and_unpin`, `test_02_pin_unknown_404_and_bad_id_400` — pin
  behaviour (W24); they do not touch this module.
