# Rex pilot Compose handoff

This is the isolated, chat-only review target. It is not a drop-in replacement for the general Compose stack. Use a distinct project and throwaway synthetic data for rehearsals. Do not run old and new stacks against the same database, bot, or webhook.

## Before any activation

- Render the exact Compose files, including any intended override, with `docker compose ... config`. Verify the root guarded `Dockerfile`, `pilot_ingress:create_app --factory`, explicit receipt mode, no worker, loopback-only Web port, internal database network, and migration-success dependency. An override can defeat those settings. Verify the rendered result, not just the base file. Test the actual image and service startup separately; a valid rendered file proves only configuration.
- Keep migration-owner credentials only on the migration job. Apply the reviewed PostgreSQL schema via that job and verify revision `0057_tg_receipt_retention`, RLS and restricted runtime-role privileges. Test that a failed migration blocks API start in the actual container environment. Keep the ledger and its identity namespace intact during application rollback.
- The older pilot Compose could default to Redis receipts. `0057` acts only on the PostgreSQL ledger and cannot migrate or recover Redis dedupe state. Do not assume continuity on a legacy bot or handler. Before reusing any ingress, independently verify that all old writers are off its routing, drain in-flight requests, reconcile indeterminate effects, and verify the database, tenant, bot and receipt-key namespace. If continuity cannot be proved, keep Telegram closed. Never repoint or clear a legacy webhook or ledger as part of a synthetic rehearsal.
- An auth-protected Web preview should use `safe_stop` with Telegram unconfigured. Before any separately authorized Telegram-enabled use, a restricted synthetic webhook smoke must prove readiness beyond `/readyz`: authenticated exact completed-repeat acknowledgement, refusal of mismatched or unauthenticated updates, one synthetic pending receipt advancing to complete once, unchanged receipt key/body fingerprint, and no actual Telegram send during the fixture. Verify database/role/tenant identity separately; readiness is only a health check. Test `safe_stop` against the same ledger with no mutations or dispatch.

The local Python lifespan test uses the full guarded app, a PostgreSQL Unix socket and synthetic transport with the runtime role, including pooled startup and cleanup. It is not a Docker runtime, managed TLS, live Telegram delivery, or mixed-instance drain proof. Do not use that test as approval to deploy.

## Receipt backup and restore

The manual JSON export is not a pilot disaster-recovery backup. It excludes the Telegram receipt ledger and the local Gmail review/attempt journal. Older versions of the manual export did not limit every table with `--tenant`. Do not distribute either version as a tenant archive: the scoped export is still for a trusted operator, not tenant delivery.

Back up the isolated pilot database privately, including schema and all receipt rows, using the approved PostgreSQL backup path. Keep the exact bot, tenant and receipt-key identity in their approved storage, separate from the dump. Restoring a dump with another key, an empty ledger, or stale state behind previously admitted updates does not prove continuity. Keep ingress closed until the ledger and indeterminate effects are reconciled. Do not use the app role to take the full backup or hand out a dump as a user export.

The local integration rehearsal uses `pg_dump` and `pg_restore` over a private Unix socket into a new throwaway database. With the same synthetic receipt identity, it checks exact rows, archive markers, Alembic stamp, tenant RLS, no runtime delete permission, and preservation of completed, pending and in-doubt outcomes. Have same-major or compatible PostgreSQL client tools on `PATH` when running this opt-in test. This does not validate a hosted restore, database-role recreation, permissions on another host, backup encryption, or the freshness of any real backup. After an approved restore, recheck the start gate and privileges below before opening ingress.

## Startup gate and database privileges

Rex starts closed to HTTP until the guarded lifespan completes both the receipt-schema check and the application's normal startup. Uvicorn must run with `--lifespan on`; a preview adapter that skips lifespan must remain unavailable, not bypass this gate. Confirm a protected preview actually runs the required lifespan before treating any endpoint as usable. A closed response is intentionally generic and does not identify the database, role or revision.

The migration owner owns `alembic_version`. Give the runtime role SELECT only on that table, including after restore: verify effective privileges through role membership and defaults, not just the last explicit grant. Review any broad database/default grants for accidental INSERT, UPDATE, DELETE or stronger permissions. Preserve a separate nonowner runtime role, RLS, tenant binding and receipt-column privileges. The startup check confirms the pinned version and archive-column read via the runtime role; it does not certify database identity, grants/RLS as a whole, or actual pooled admission. After migration/restore verify these independently and use the approved synthetic webhook check. Advance the exact revision pin only with a reviewed migration.

### Pre-preview operator checklist

1. Render the complete target configuration and inspect the deployed route map. Every API path, including readiness and webhooks, must reach the guarded factory. Bring up only the isolated target. The general `app.main:app` entrypoint and its DB-only `/readyz` are not evidence of a guarded pilot. Check the actual adapter runs ASGI lifespan; the latch stays closed until delivery of the ASGI startup acknowledgement succeeds and closes before normal or abnormal shutdown cleanup. An early first request may receive a brief `503` with `Cache-Control: no-store`; retry readiness instead of opening the gate early. Use one lifespan per app instance. Still verify the real adapter does not route requests prematurely or skip lifespan.
2. Inspect the actual protected preview URL while signed out, followed by the normal authenticated preview. In both cases check the HTML, the hashed JavaScript referenced by that HTML and the service-worker response. A CDN may serve assets outside ASGI. Verify each response is protected as intended and does not expose private content on another generated origin. Use the approved access path, never a protection bypass. Confirm the canonical production alias, webhook, and legacy services remain untouched.
3. After every migration or restore, run the read-only query below in the intended isolated database as the actual runtime login, then again under its effective receipt role (`SET LOCAL ROLE ai_app_user` inside a read-only transaction). Expect `can_read` true and all other fields false. A missing row, inability to verify, extra grants, or possible owner-membership fails the preview gate. The migration owner may need to fix privileges separately; do not grant write access to clear a startup error. Verify tenant RLS and one synthetic pooled webhook-and-receipt smoke separately; this startup probe uses a bounded, non-pooled connection.

```sql
SELECT
  has_table_privilege(current_user, c.oid, 'SELECT') AS can_read,
  pg_has_role(current_user, c.relowner, 'MEMBER') AS owner_or_member,
  has_table_privilege(current_user, c.oid, 'SELECT WITH GRANT OPTION')
    OR has_any_column_privilege(current_user, c.oid, 'SELECT WITH GRANT OPTION') AS can_grant_read,
  has_any_column_privilege(current_user, c.oid, 'INSERT')
    OR has_any_column_privilege(current_user, c.oid, 'UPDATE')
    OR has_table_privilege(current_user, c.oid, 'DELETE')
    OR has_table_privilege(current_user, c.oid, 'TRUNCATE')
    OR has_any_column_privilege(current_user, c.oid, 'REFERENCES')
    OR has_table_privilege(current_user, c.oid, 'TRIGGER') AS can_modify_or_extend
FROM pg_catalog.pg_class AS c
WHERE c.oid = to_regclass('public.alembic_version');
```

Inspect broad and inherited privileges alongside this proof. Where supported by the PostgreSQL major version, also inspect maintenance privileges. Keep the result as booleans in the review record; do not copy the DSN or secrets into it.
