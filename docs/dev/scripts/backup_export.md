# `scripts/backup_export.py`

Manual JSON export of the user data tables.

## What it does

Reads an allowlist of tables (`EXPORT_TABLES`, `backup_export.py:25-32`) through the app's DB layer (SQLite or PostgreSQL per `DATABASE_URL`). Columns whose name matches `password|hash|secret|token|embedding` are dropped (`DROP_COLUMN_RE`, `:52`; `clean_row`, `:55`). Credential and operational tables are listed in `EXPORT_EXCLUDED` with a reason (`:37-49`); a unit test requires every table to be in one list or the other. With `--tenant`, rows are filtered by `tenant_id`, and the per-user tables `contacts` and `contact_tags` are scoped through `tenant_memberships` (`USER_SCOPED_TABLES`, `:34`; `export`, `:59`). The output file is created with mode 0600 (`write_private`, `:82-83`).

## Usage

```
python scripts/backup_export.py OUTPUT.json [--tenant TENANT_ID]
```

## Arguments

- `OUTPUT.json` (required, first positional).
- `--tenant ID`: limit to one tenant (`:95`).

## Exit codes

- `0`: exported; prints the row and table counts (`:102`).
- `2`: no output path given (`:93`).

## Reads

- The database named by `DATABASE_URL`.

## Writes

- `OUTPUT.json`, format `a30-backup/1`, mode 0600 (overwrites). It holds personal content (messages, memory, documents, contacts). Store it privately and keep it out of git.

## Called by

- Manual: `docs/OPERATOR_RUNBOOK.md` item 3; `docs/DATA_SAFETY_AR.md`.
- Test: `tests/unit/test_backup_export_h07.py`.

## Notes

It is not a restore tool. Document chunks are excluded; re-index documents after any restore.

Citations are `file:line` against this tree; line numbers drift, so search for the named function if one has moved.
