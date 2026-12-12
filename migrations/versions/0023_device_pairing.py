"""Device pairing (op 12): one-time pairing codes, commands-only device tokens, command queue. Additive only.

Revision ID: 0023_device_pairing
Revises: 0022_access_tier
"""
from __future__ import annotations

from alembic import op

revision = "0023_device_pairing"
down_revision = "0022_access_tier"
branch_labels = None
depends_on = None

TABLES = ("device_pairing_codes", "device_tokens", "device_commands")


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS device_pairing_codes (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            device_id UUID NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
            code_hash TEXT NOT NULL,
            created_by UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            expires_at TIMESTAMPTZ NOT NULL,
            used_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS idx_device_pairing_codes_hash ON device_pairing_codes(tenant_id, code_hash);

        CREATE TABLE IF NOT EXISTS device_tokens (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            device_id UUID NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            scope TEXT NOT NULL DEFAULT 'commands' CHECK (scope IN ('commands')),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            last_used_at TIMESTAMPTZ,
            revoked_at TIMESTAMPTZ
        );

        CREATE TABLE IF NOT EXISTS device_commands (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            device_id UUID NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
            kind TEXT NOT NULL,
            payload JSONB NOT NULL DEFAULT '{}'::jsonb,
            status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'delivered', 'done', 'failed')),
            result JSONB,
            created_by UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            delivered_at TIMESTAMPTZ,
            completed_at TIMESTAMPTZ
        );
        CREATE INDEX IF NOT EXISTS idx_device_commands_device ON device_commands(tenant_id, device_id, status);
        """
    )
    for tbl in TABLES:
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {tbl} TO ai_app_user;")
        op.execute(
            f"""
            ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;
            ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;
            DROP POLICY IF EXISTS tenant_isolation ON {tbl};
            CREATE POLICY tenant_isolation ON {tbl}
                USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
                WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
            """
        )


def downgrade() -> None:
    for tbl in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS {tbl};")
