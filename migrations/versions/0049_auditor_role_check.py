"""M10: allow the 'auditor' role in tenant_memberships. Widens a CHECK constraint, no data change.

Revision ID: 0049_auditor_role_check
Revises: 0048_soc_proposed_by
"""
from __future__ import annotations

from alembic import op

revision = "0049_auditor_role_check"
down_revision = "0048_soc_proposed_by"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE tenant_memberships DROP CONSTRAINT IF EXISTS tenant_memberships_role_check")
    op.execute(
        "ALTER TABLE tenant_memberships ADD CONSTRAINT tenant_memberships_role_check "
        "CHECK (role IN ('owner', 'admin', 'operator', 'developer', 'reviewer', 'auditor', 'member'))"
    )


def downgrade() -> None:
    # Rows with role 'auditor' would violate the narrower check; keep the wider one.
    pass
