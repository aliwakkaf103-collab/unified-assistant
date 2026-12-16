# Running the Postgres integration workflow (a30-postgres-tests.yml)

The workflow runs `tests/integration` against a throwaway PostgreSQL 16 + pgvector service container on a free GitHub runner. It is manual-only on purpose (`workflow_dispatch`): an always-on check would gate Render's `autoDeployTrigger=checksPass`. Promote it to `pull_request` after it has a stable green history.

## Run it

GitHub UI: Actions -> "A30 Postgres Integration Tests" -> Run workflow -> pick the branch.

CLI:

```
gh workflow run a30-postgres-tests.yml --ref main
gh run list --workflow=a30-postgres-tests.yml --limit 3
```

## What the job does, in order

1. Starts `pgvector/pgvector:pg16` as a service (database `a30_ci`, throwaway password, health-checked with pg_isready).
2. Installs the pinned Python dependencies.
3. Creates the `vector` and `pgcrypto` extensions (no alembic migration creates them; prod Neon has them preinstalled).
4. Applies the full migration chain: `alembic -c migrations/alembic.ini upgrade head`. Migration 0002 creates the least-privilege `ai_app_user` role from `POSTGRES_APP_PASSWORD` (a throwaway CI value in the workflow env, 24+ chars as the migration requires).
5. Runs `python3 -m pytest tests/integration -q` with `TEST_POSTGRES_URL` (owner role) and `TEST_POSTGRES_APP_URL` (the `ai_app_user` role) pointing at the container.

All credentials in the workflow file are CI-only throwaway values for the ephemeral container. Nothing touches production Neon; there are no migrations against any real database.

## If it fails

- "extension vector does not exist": the service image changed; pin `pgvector/pgvector:pg16` and check the extension step ran before alembic.
- "POSTGRES_APP_PASSWORD must be set (at least 24 characters)": the env block was edited; restore a 24+ char value.
- RLS tests failing on role errors: migration 0002 did not complete; read the alembic step log first.
- Tests skipped instead of run: `TEST_POSTGRES_URL` missing from the job env; every test in tests/integration skips without it, so a green-but-all-skipped run is a misconfiguration, not a pass. The job log line "N passed, M skipped" should show the LLM smoke tests as the only skips (they need real provider keys by design).

## Local equivalent

With any local PostgreSQL 16 + pgvector:

```
createdb a30_ci
psql -d a30_ci -c 'CREATE EXTENSION IF NOT EXISTS vector; CREATE EXTENSION IF NOT EXISTS pgcrypto;'
DATABASE_URL=postgresql://localhost/a30_ci POSTGRES_APP_PASSWORD=<24+ chars> alembic -c migrations/alembic.ini upgrade head
TEST_POSTGRES_URL=postgresql://localhost/a30_ci python3 -m pytest tests/integration -q
```
