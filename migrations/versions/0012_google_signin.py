"""Link Google identities to users for Sign in with Google.

Revision ID: 0012_google_signin
Revises: 0011_user_token_version
"""
from __future__ import annotations

from alembic import op

revision = "0012_google_signin"
down_revision = "0011_user_token_version"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS google_sub TEXT;")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_google_sub_key ON users (google_sub) WHERE google_sub IS NOT NULL;")


def downgrade() -> None:
    pass
