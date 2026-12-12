# `scripts/rls_probe.py`

Developer page for `scripts/rls_probe.py` (397 lines), read at base commit `0ac4617a`. Row-level-security probe suite (op S18). It only reports; it changes no policy.

## Modes (`main()`, line 368; sub-commands `db` and `api` at lines 371 and 374)

**`db --dsn DSN [--json]`** connects with a role that can `SET ROLE ai_app_user` (owner or superuser). `run_db_probe()` discovers every `public` table with a `tenant_id` column from `pg_catalog` (`discover_tenant_tables()`, line 56) and probes each as `ai_app_user` with `SET LOCAL ROLE` plus the `app.tenant_id` setting (`_as_app()`, line 106). Everything runs in one transaction that is rolled back, so nothing persists. Statements run in savepoints (`_sp()`, line 90).

Checks recorded with `report.add()` include:

- Role: `ai_app_user` exists, is not superuser, is NOBYPASSRLS.
- Per tenant table: RLS enabled and forced, a policy keyed on `app.tenant_id`, no `USING (true)` policy, cross-tenant INSERT denied, own-tenant INSERT passes RLS, no foreign rows visible, no rows without tenant context, cross-tenant UPDATE and DELETE affect 0 rows, an UPDATE cannot move a row to another tenant.
- Seeded checks on `projects` and `tenant_memberships` between two generated tenants.
- Append-only tables (`APPEND_ONLY = ("audit_events",)`, line 30): the app role has no UPDATE or DELETE grant.
- No grants to PUBLIC, and tenant-less tables (`discover_tenantless_tables()`, line 71) have RLS enabled and forced.

**`api --base-url URL [--allow-writes] [--invite-code C] [--json]`** is a black-box probe over HTTP with two disposable tenants. `api_plan()` (line 282) prints the plan and is the default; `run_api_probe()` (line 295) registers tenants and creates rows, so it refuses to run without `--allow-writes` (docstring and test `test_api_mode_is_a_dry_run_without_allow_writes`).

Exit codes (docstring): 0 no gap, 1 at least one gap (`return 1 if report.gaps else 0`), 2 usage or connection error.

## Who calls it

No workflow or other script. Named in `docs/RUNBOOK_QUICKSTART.md`, `../../../../../../../03_Archive/A30_AI_Executive/docs-history/ops_plan.md`, `../../../../../../../03_Archive/A30_AI_Executive/docs-history/PG_SWEEP_WAVE15_2026-12-05.md` and `docs/dev/REPO_MAP.md`.

## Tests

`tests/unit/test_rls_probe_s18.py`: `test_enumeration_finds_the_known_tables`, `test_every_tenant_table_is_enabled_forced_and_has_a_policy`, `test_sqlite_tenant_tables_keep_tenant_id_not_null`, `test_api_denies_cross_tenant_access_with_404`, `test_api_mode_is_a_dry_run_without_allow_writes`, `test_probe_routes_exist_in_openapi`, `test_every_discovered_tenant_table_denies_cross_tenant_access`.

## Not verified

Db mode needs a Postgres with the policies applied and was not run. The check list was read from the `report.add()` calls, not from a run.
