"""Provision the non-owner application role for existing installations.

Revision ID: 0008_runtime_role_login
Revises: 0007_p8_defensive_soc
"""
from __future__ import annotations

import os

import sqlalchemy as sa
from alembic import op

revision = "0008_runtime_role_login"
down_revision = "0007_p8_defensive_soc"
branch_labels = None
depends_on = None


def upgrade() -> None:
    password = os.environ.get("POSTGRES_APP_PASSWORD", "")
    if len(password) < 24:
        raise RuntimeError(
            "POSTGRES_APP_PASSWORD must be set (at least 24 characters) before applying this migration."
        )

    bind = op.get_bind()
    bind.execute(
        sa.text("SELECT set_config('app.ai_app_user_password', :password, false)"),
        {"password": password},
    )
    op.execute(
        """
        DO $a30_role$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ai_app_user') THEN
                IF EXISTS (
                    SELECT 1
                    FROM pg_roles
                    WHERE rolname = 'ai_app_user'
                      AND (NOT rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolbypassrls)
                ) THEN
                    RAISE EXCEPTION 'ai_app_user already exists with an unsafe or non-login configuration';
                END IF;
            ELSE
                -- New PostgreSQL roles default to least privilege. Do not explicitly
                -- alter SUPERUSER or other role flags on managed database services.
                EXECUTE 'CREATE ROLE ai_app_user LOGIN PASSWORD '
                    || quote_literal(current_setting('app.ai_app_user_password'));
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
    # Keep the runtime role intact; role ownership and lifecycle belong to
    # database provisioning, not an application schema rollback.
    pass
