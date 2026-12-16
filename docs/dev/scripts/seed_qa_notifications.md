# `scripts/seed_qa_notifications.py`

Developer page for `scripts/seed_qa_notifications.py` (80 lines), read at base commit `0ac4617a`. QA helper: seeds or removes three sample notifications for one account on a deployed build.

## What it does

`seed()` (line 36) looks up the user by email (`SELECT id FROM users`, lowercased), takes the first row of `tenant_memberships` for that user, then opens a tenant-scoped `db_session` (line 49). Without `--remove` it inserts the three rows in `SAMPLES` (lines 26 to 33) into `notifications`: a `gmail_token_maintenance` expiry notice, an Arabic `task` notice, and a read `system` backup notice. Every payload gets `"qa_seed": true` (line 64). With `--remove` it deletes the user's notifications whose payload text contains `"qa_seed": true` (lines 50 to 57). `main()` (line 69) prints `{"seeded": n}` or `{"removed": n}`.

Exits with a message when no user matches the email or the user has no tenant membership (lines 41 to 46).

## Inputs and effects

`--email` (required) and `--remove`. It needs `DATABASE_URL` for `app.db.db_session` (docstring). It writes to the `notifications` table of whatever database that points to, so point it at a QA account.

## Who calls it

Nobody automatically. Mentioned in `../../../../../../../03_Archive/A30_AI_Executive/docs-history/PG_SWEEP_WAVE15_2026-12-05.md`, `docs/status/engine_gaps/ENGINE_10_GAP.md` and `docs/dev/REPO_MAP.md`.

## Tests

`tests/unit/test_seed_qa_notifications.py`: `test_seed_then_remove_only_touches_seeded_rows`, `test_unknown_user_exits`.

## Not verified

Not run against Postgres. The `LIKE '%"qa_seed": true%'` match depends on how the database renders the payload text (`CAST(payload AS TEXT)`, line 52). The unit test runs on its own database; the Postgres rendering was not checked.
