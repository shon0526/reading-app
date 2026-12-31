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
    # items_memo_check は NULL を通すので作り直さない（空文字は引き続き拒否する）
    op.alter_column("items", "memo", nullable=True, schema="public")


def downgrade() -> None:
    # memo が NULL の行があると失敗する（データは書き換えない）
    op.alter_column("items", "memo", nullable=False, schema="public")
