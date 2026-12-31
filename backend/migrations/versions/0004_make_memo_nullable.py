"""make memo nullable

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-31
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("items", "memo", nullable=True, schema="public")


def downgrade() -> None:
    op.alter_column("items", "memo", nullable=False, schema="public")
