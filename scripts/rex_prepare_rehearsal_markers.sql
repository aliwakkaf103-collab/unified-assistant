-- Run only as the migration owner of the separately approved, fresh rehearsal DB.
-- Existing reader credentials must be created in the approved secret flow, never here.
-- Use a client configured to stop on the first error.
BEGIN;

DO $$
BEGIN
    IF current_database() !~ '^rex_rehearsal_[a-z0-9_]{1,45}$' THEN
        RAISE EXCEPTION 'Use the separately verified rehearsal database';
    END IF;
    IF (SELECT array_agg(version_num ORDER BY version_num) FROM public.alembic_version)
           IS DISTINCT FROM ARRAY['0057_tg_receipt_retention']::varchar[] THEN
        RAISE EXCEPTION 'Required rehearsal schema version is missing';
    END IF;
    IF EXISTS (SELECT 1 FROM public.tenants) OR EXISTS (SELECT 1 FROM public.users)
           OR EXISTS (SELECT 1 FROM public.telegram_pilot_receipts) THEN
        RAISE EXCEPTION 'Rehearsal markers require an empty freshly migrated database';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_catalog.pg_roles r
        WHERE r.rolname = 'rex_rehearsal_reader' AND r.rolcanlogin AND NOT r.rolsuper
            AND NOT r.rolbypassrls AND NOT r.rolcreaterole AND NOT r.rolcreatedb
            AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members m WHERE m.member = r.oid)
    ) THEN
        RAISE EXCEPTION 'Create the separate unprivileged rehearsal login first';
    END IF;
END;
$$;

INSERT INTO public.tenants (id, slug, name) VALUES
    ('00000000-0000-4000-8000-0000000000a1', 'rex-rehearsal-marker-a', 'Inert rehearsal marker A'),
    ('00000000-0000-4000-8000-0000000000b2', 'rex-rehearsal-marker-b', 'Inert rehearsal marker B');
INSERT INTO public.telegram_pilot_receipts (tenant_id, receipt_key, body_digest, phase, archived_at) VALUES
    ('00000000-0000-4000-8000-0000000000a1', repeat('a',64), repeat('b',64), 'complete', now()),
    ('00000000-0000-4000-8000-0000000000b2', repeat('c',64), repeat('d',64), 'complete', now());
GRANT USAGE ON SCHEMA public TO rex_rehearsal_reader;
GRANT SELECT (version_num) ON public.alembic_version TO rex_rehearsal_reader;
GRANT SELECT (tenant_id, archived_at) ON public.telegram_pilot_receipts TO rex_rehearsal_reader;
COMMIT;
