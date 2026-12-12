# `scripts/migration_dryrun_check.py`

Static check of the Alembic migration chain. No database needed.

## What it does

Parses each file in `migrations/versions` with `ast` (`load`, `migration_dryrun_check.py:21`) and `check` (`:44`) reports: duplicate revision ids, a missing revision, a `down_revision` that does not exist, docstring `Revision ID` / `Revises` that disagree with the code, missing `upgrade()` or `downgrade()`, filenames without a numeric prefix, non-consecutive prefixes, not exactly one root, not exactly one head.

## Usage

```
python scripts/migration_dryrun_check.py [versions_dir]
```

## Arguments

- `versions_dir` (optional): default `migrations/versions` under the project (`:18`).

## Exit codes

- `0`: no problems (`:87`).
- `1`: at least one `PROBLEM:` line printed.

## Reads

- Migration `.py` files only.

## Writes

Stdout only.

## Called by

- Manual pre-deploy step: `docs/OPERATOR_RUNBOOK.md` item 4, and `docs/RUNBOOK_QUICKSTART.md`. Not wired into a workflow in this tree.
- Test: `tests/unit/test_migration_dryrun_h06.py`.

## Notes

It checks structure, not that the SQL runs. It does not connect to a database.

Citations are `file:line` against this tree; line numbers drift, so search for the named function if one has moved.
