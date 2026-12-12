# How to Add a Migration

How to add one new Alembic migration to the A30 database, keeping the chain at exactly one head. All paths are under `01_Projects/A30_AI_Executive/Implementation/AI-Platform/`.

## The chain today

There are 39 migrations in `migrations/versions/`, numbered `0001` to `0039`, forming one straight line: each file sets `down_revision` to the previous migration's revision id, and only one revision has no child. The current head is `0039_perf_indexes` (checked 2026-12-05 with `python scripts/migration_dryrun_check.py`: "39 migrations checked, 0 problem(s)"). Source: `migrations/versions/0039_perf_indexes.py`; `scripts/migration_dryrun_check.py`.

## Layout

- `migrations/alembic.ini` — Alembic config. It sets `script_location = migrations` and `prepend_sys_path = .`; it does not hold a database URL.
- `migrations/env.py` — reads the database URL from the `DATABASE_URL` environment variable at run time, rewriting a `postgresql://` (or `postgres://`) prefix to `postgresql+psycopg://` because the project installs psycopg v3, not psycopg2.
- `migrations/versions/NNNN_name.py` — one file per migration, named with a zero-padded number and a short snake-case name.
- `migrations/sql/AI_PostgreSQL_Schema_v2_0.sql` — the full base schema, loaded only by migration `0001`. Do not edit it for a new migration; new changes go in a new version file.
- `migrations/versions/0001_initial_schema.py` shows the pattern: `revision`, `down_revision`, `branch_labels = None`, `depends_on = None`, plus `upgrade()` and `downgrade()`.

## Steps

### 1. Find the current head

Read the newest file in `migrations/versions/` and confirm it is the only head:

```bash
python scripts/migration_dryrun_check.py
```

It checks, without a database: unique revision ids, exactly one head, every `down_revision` exists, one root, numeric file prefixes in order, and that every file defines `upgrade()` and `downgrade()`. It exits 1 on any problem. Source: `scripts/migration_dryrun_check.py`.

### 2. Create the new file

Copy the header pattern of the latest migration (today `0039_perf_indexes.py`) into `migrations/versions/0040_<short_name>.py`:

```python
"""One-line description of what this migration changes.

Revision ID: 0040_<short_name>
Revises: 0039_perf_indexes
"""
from alembic import op

revision = "0040_<short_name>"
down_revision = "0039_perf_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("...")
```

Rules that the existing files follow: the `Revision ID` in the docstring must match the `revision` variable, and `Revises` must match `down_revision` (the dry-run check verifies both). The revision id is the file name without `.py`. Number the file one above the current head; do not reuse a number and do not branch off an older migration — that is what creates a second head.

### 3. Write upgrade() and downgrade()

- `upgrade()` applies the change; `downgrade()` must undo it. Every migration in the chain defines both.
- Prefer additive, idempotent SQL: `CREATE TABLE IF NOT EXISTS`, `ADD COLUMN IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`, `DROP ... IF EXISTS`. Examples: `0002_p1_rls_and_core_tables.py`, `0021_pg_index_gaps.py`, `0039_perf_indexes.py`.
- Keep `upgrade()` safe to run twice and safe to run while the app is up where possible. Migration `0024` does an `UPDATE` and then `SET NOT NULL` in the same upgrade; the project note in `docs/DATA_SAFETY.md` says such steps take short locks and are fine at current table sizes, but should be revisited before tables get large.
- If the change adds a table that holds tenant data, also enable row-level security on it and add it to the tenant-table list, following `0002_p1_rls_and_core_tables.py` (which turns on forced RLS for the tenant tables) and `0009_tenant_membership_rls.py`.
- If the change needs a database role or password (like `0008_runtime_role_login.py`, which requires a long app password from the environment), read it from the environment; never write a password, key, or other secret into the migration file.
- Do not edit an old migration that has already run somewhere. A new change always means a new file at the head.

### 4. Check the chain again

```bash
python scripts/migration_dryrun_check.py
```

It must print `0 problem(s)`. If it reports a second head, two files claim the same parent — rebase the new file onto the real head instead of merging the branches.

### 5. Apply it locally

Against a local or scratch PostgreSQL database (the API uses PostgreSQL with pgvector; SQLite is development-only for the API and does not run these migrations):

```bash
DATABASE_URL=<redacted> \
  alembic -c migrations/alembic.ini upgrade head
```

Source: `README.md` ("Applying migrations manually (Alembic)") and `docs/RUNBOOK_QUICKSTART.md`. `upgrade head` applies every migration up to the single head. Check the result with `alembic -c migrations/alembic.ini current` (should show the new revision) and test the rollback with `alembic -c migrations/alembic.ini downgrade -1` followed by `upgrade head` again. `docs/DATA_SAFETY.md` records that this up/down round-trip was done on real PostgreSQL 16 for the chain up to `0037`.

### 6. How production applies it

In production the API entrypoint runs `alembic -c migrations/alembic.ini upgrade head` at startup with the owner database role, before starting the API and worker, which then connect as the restricted `ai_app_user` role. Source: `apps/api/render_entrypoint.py`; `../../../../../../03_Archive/A30_AI_Executive/docs-history/RLS_EMAIL_LOGIN_CODES_FINDING.md`. Local Docker Compose does the same on container start (`infra/containers/docker-compose.yml` and `docker-compose.prod.yml`). You do not need to run migrations by hand on the live database; a new migration file merged to `main` is picked up on the next deploy.

## Common mistakes

- Branching: two new migrations with the same `down_revision` give two heads, and `upgrade head` then refuses to pick one. Fix by pointing the newer file at the real head.
- Editing an old migration: databases that already applied it will not re-run it, so the change silently never lands there.
- Forgetting `downgrade()`: the dry-run check fails, and a bad deploy cannot be rolled back.
- Putting a secret in the file: migration files are committed to the repo. Setting names only, never values.
