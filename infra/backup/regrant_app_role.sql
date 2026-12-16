-- Re-apply the runtime role's privileges after a restore made with --no-privileges.
-- Mirrors infra/backup/migrate_render_to_neon.py (_grant_runtime_role). The role itself must already exist.
-- Run as the database owner: psql "$DB_URL" -v ON_ERROR_STOP=1 -f infra/backup/regrant_app_role.sql
GRANT USAGE ON SCHEMA public TO ai_app_user;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO ai_app_user;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO ai_app_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO ai_app_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO ai_app_user;
DO $$ BEGIN
  IF to_regclass('public.audit_events') IS NOT NULL THEN
    REVOKE UPDATE, DELETE ON TABLE public.audit_events FROM ai_app_user;
  END IF;
END; $$;
