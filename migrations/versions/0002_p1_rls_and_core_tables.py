"""Add FORCE RLS, app role, refresh_tokens, devices, documents, skills, notifications, usage_records

Revision ID: 0002_p1_rls_and_core_tables
Revises: 0001_initial_schema
Create Date: 2026-11-23
"""
from alembic import op
import os
import sqlalchemy as sa

revision = "0002_p1_rls_and_core_tables"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None

TENANT_TABLES = [
    "tenant_memberships",
    "projects",
    "agent_definitions",
    "agent_instances",
    "tasks",
    "task_dependencies",
    "conversations",
    "messages",
    "memory_items",
    "tool_connections",
    "approval_requests",
    "audit_events",
    "outbox_events",
    "idempotency_records",
    "refresh_tokens",
    "devices",
    "documents",
    "document_chunks",
    "skills",
    "notifications",
    "usage_records",
]


def upgrade() -> None:
    # 1. Extend tasks table for cooperative cancellation, retries, and structured plans
    op.execute(
        """
        ALTER TABLE tasks
            ADD COLUMN IF NOT EXISTS plan_json JSONB NOT NULL DEFAULT '{}'::jsonb,
            ADD COLUMN IF NOT EXISTS attempt_count INTEGER NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS cancel_requested_at TIMESTAMPTZ;
        """
    )

    # 2. Refresh Tokens (for rotatable Bearer/Cookie sessions & revocation)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS refresh_tokens (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            token_hash TEXT NOT NULL UNIQUE,
            family_id UUID NOT NULL,
            device_id UUID,
            expires_at TIMESTAMPTZ NOT NULL,
            revoked_at TIMESTAMPTZ,
            replaced_by_id UUID REFERENCES refresh_tokens(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user ON refresh_tokens (tenant_id, user_id);
        """
    )

    # 3. Devices (Android A30 & multi-device capability registry)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS devices (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            platform TEXT NOT NULL CHECK (platform IN ('android', 'web', 'desktop')),
            device_name TEXT NOT NULL,
            model TEXT NOT NULL DEFAULT '',
            os_version TEXT NOT NULL DEFAULT '',
            capabilities JSONB NOT NULL DEFAULT '{}'::jsonb,
            shizuku_available BOOLEAN NOT NULL DEFAULT FALSE,
            status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'revoked', 'offline')),
            last_seen_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS idx_devices_tenant_user ON devices (tenant_id, user_id);
        """
    )

    # 4. Documents & Knowledge Base Chunks (pgvector)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS documents (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            project_id UUID REFERENCES projects(id) ON DELETE RESTRICT,
            owner_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            filename TEXT NOT NULL,
            storage_key TEXT NOT NULL,
            mime_type TEXT NOT NULL,
            size_bytes BIGINT NOT NULL CHECK (size_bytes >= 0),
            checksum TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'processing', 'indexed', 'failed', 'deleted')),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE IF NOT EXISTS document_chunks (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            chunk_index INTEGER NOT NULL CHECK (chunk_index >= 0),
            content TEXT NOT NULL,
            embedding vector(1536),
            metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (document_id, chunk_index)
        );
        CREATE INDEX IF NOT EXISTS idx_doc_chunks_tenant_doc ON document_chunks (tenant_id, document_id);
        """
    )

    # 5. Skills Registry (Sandbox-tested skills)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS skills (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            name TEXT NOT NULL,
            version TEXT NOT NULL DEFAULT '1.0.0',
            description TEXT NOT NULL DEFAULT '',
            manifest JSONB NOT NULL DEFAULT '{}'::jsonb,
            checksum TEXT NOT NULL,
            risk_level TEXT NOT NULL DEFAULT 'medium' CHECK (risk_level IN ('low', 'medium', 'high', 'critical')),
            approval_status TEXT NOT NULL DEFAULT 'draft' CHECK (approval_status IN ('draft', 'tested', 'approved', 'rejected', 'deprecated')),
            approved_by UUID REFERENCES users(id) ON DELETE RESTRICT,
            approved_at TIMESTAMPTZ,
            created_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (tenant_id, name, version)
        );
        """
    )

    # 6. Notifications & Usage/Cost Metering
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS notifications (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            notification_type TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL DEFAULT '',
            payload JSONB NOT NULL DEFAULT '{}'::jsonb,
            read_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS idx_notifications_user_unread ON notifications (tenant_id, user_id, created_at DESC);

        CREATE TABLE IF NOT EXISTS usage_records (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            user_id UUID REFERENCES users(id) ON DELETE RESTRICT,
            project_id UUID REFERENCES projects(id) ON DELETE RESTRICT,
            task_id UUID REFERENCES tasks(id) ON DELETE RESTRICT,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            tokens_in INTEGER NOT NULL DEFAULT 0 CHECK (tokens_in >= 0),
            tokens_out INTEGER NOT NULL DEFAULT 0 CHECK (tokens_out >= 0),
            cost_usd NUMERIC(12, 6) NOT NULL DEFAULT 0.000000 CHECK (cost_usd >= 0),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS idx_usage_tenant_created ON usage_records (tenant_id, created_at DESC);
        """
    )

    # 7. Enforce FORCE ROW LEVEL SECURITY + USING/WITH CHECK on all tenant-scoped tables
    for tbl in TENANT_TABLES:
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {tbl};")
        op.execute(
            f"""
            CREATE POLICY tenant_isolation ON {tbl}
                USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
                WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
            """
        )

    # Users may discover only their own memberships before choosing a tenant.
    # This SELECT-only policy avoids granting cross-tenant membership writes.
    op.execute(
        """
        DROP POLICY IF EXISTS membership_self_read ON tenant_memberships;
        CREATE POLICY membership_self_read ON tenant_memberships
            FOR SELECT
            USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
        """
    )

    # 8. Create a non-owner, least-privilege runtime role (NOBYPASSRLS).
    app_password = os.environ.get("POSTGRES_APP_PASSWORD", "")
    if len(app_password) < 24:
        raise RuntimeError("POSTGRES_APP_PASSWORD must be set (at least 24 characters) before applying this migration.")

    op.get_bind().execute(
        sa.text("SELECT set_config('app.ai_app_user_password', :password, false)"),
        {"password": app_password},
    )
    op.execute(
        """
        DO $a30_role$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ai_app_user') THEN
                -- Create once with PostgreSQL's secure defaults. Never ALTER ROLE:
                -- managed database owners may not own pre-existing roles.
                EXECUTE 'CREATE ROLE ai_app_user LOGIN PASSWORD '
                    || quote_literal(current_setting('app.ai_app_user_password'));
            ELSIF NOT EXISTS (
                SELECT 1 FROM pg_roles
                WHERE rolname = 'ai_app_user'
                  AND rolcanlogin
                  AND NOT rolsuper
                  AND NOT rolcreatedb
                  AND NOT rolcreaterole
                  AND NOT rolbypassrls
            ) THEN
                RAISE EXCEPTION 'ai_app_user exists but is not a safe LOGIN role; repair role ownership/configuration before migration';
            END IF;
        END $a30_role$;
        GRANT USAGE ON SCHEMA public TO ai_app_user;
        GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO ai_app_user;
        GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO ai_app_user;
        ALTER DEFAULT PRIVILEGES IN SCHEMA public
            GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO ai_app_user;
        ALTER DEFAULT PRIVILEGES IN SCHEMA public
            GRANT USAGE, SELECT ON SEQUENCES TO ai_app_user;
        REVOKE UPDATE, DELETE ON audit_events FROM ai_app_user;
        """
    )


def downgrade() -> None:
    op.execute("REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM ai_app_user;")
    for tbl in ["usage_records", "notifications", "skills", "document_chunks", "documents", "devices", "refresh_tokens"]:
        op.execute(f"DROP TABLE IF EXISTS {tbl} CASCADE;")
    op.execute(
        """
        ALTER TABLE tasks
            DROP COLUMN IF EXISTS cancel_requested_at,
            DROP COLUMN IF EXISTS attempt_count,
            DROP COLUMN IF EXISTS plan_json;
        """
    )
