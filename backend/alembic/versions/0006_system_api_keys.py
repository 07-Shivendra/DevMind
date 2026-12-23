"""system api keys

Revision ID: 0006_system_api_keys
Revises: 0005_audit_logs
Create Date: 2026-08-09

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_system_api_keys"
down_revision: str | None = "0005_audit_logs"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("api_keys", "organization_id", nullable=True)
    op.add_column("api_keys", sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("api_keys", "is_system")
    op.alter_column("api_keys", "organization_id", nullable=False)
