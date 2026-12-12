# `scripts/neon_backup.py`

Developer page for `scripts/neon_backup.py` (103 lines), read at base commit `0ac4617a`. Makes an encrypted `pg_dump` of the live Neon database. It does not write to the database.

## What it does

`main()` (line 50) asks the Neon API for the owner connection URI (`neon()`, line 33, a GET to the Neon console API with the key as a Bearer header), runs `pg_dump -Fc --no-owner --no-acl` (line 73), lists the dump with `pg_restore -l` (line 80), rejects it if it cannot be listed or has fewer `TABLE DATA` entries than `A30_BACKUP_MIN_TABLES` (default 30, lines 83 to 88), encrypts it with `openssl enc -aes-256-cbc -pbkdf2 -iter 200000` (line 89), deletes the plain dump in a `finally` block (lines 91 to 94), and prints a JSON line with file, bytes, table count and sha256 (line 96). Output file name: `a30-neon-<UTC stamp>.dump.enc` (lines 69 to 72). The decrypt command is in the docstring (line 10).

## Inputs

- Arguments: `--key-file`, `--pass-file`, `--out` (required), `--pg-bin`, `--report-url`, `--report-token-file` (lines 52 to 57). The Neon API key and passphrase are read from files, never from argv or env.
- Environment: `NEON_PROJECT` and `NEON_BRANCH` are required, `NEON_DATABASE` (default `a30_ai_platform_migrated`) and `NEON_ROLE` (default `a30_app`) are optional (lines 64 to 67). `_env()` (line 26) exits when a required value is empty. The repo is public, so these identifiers are not committed.
- Needs `pg_dump`, `pg_restore` and `openssl` on `PATH` (`--pg-bin` prepends a directory, line 62).

## Optional backup report

With both `--report-url` and `--report-token-file`, `report()` (line 39) POSTs `{"ok": ...}` plus size, table count and sha256 on success. It never raises and never changes the exit code. The receiving route is described in `docs/BACKUP_STATUS.md` and `apps/api/app/backup_status.py`, which answers 404 unless `A30_BACKUP_REPORT_TOKEN` and `A30_BACKUP_REPORT_TENANT_ID` are both set (lines 1 to 4, 36 to 37 of that file).

## Exit codes

0 on success. 1 when `pg_dump` fails or the dump is rejected (lines 74 to 78, 84 to 88). A failed `openssl` run raises `CalledProcessError` through `check=True`.

## Who calls it

Nothing under `.github/` references it. `apps/api/app/backup_status.py` names it in its docstring. `docs/DISASTER_RECOVERY.md` and `docs/BACKUP_STATUS.md` describe the backup flow. How the weekly run is scheduled is not verified from the repo.

## Tests

`tests/unit/test_neon_backup_guard_b7.py`: `test_dump_with_too_few_tables_is_rejected`, `test_unlistable_dump_is_rejected`, `test_full_dump_reports_ok`.

## Not verified

Not run against Neon. Whether `A30_BACKUP_MIN_TABLES=30` matches the current table count was not checked.
