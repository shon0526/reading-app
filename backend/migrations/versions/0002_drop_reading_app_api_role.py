"""drop reading_app_api role

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-20
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("drop role if exists reading_app_api")


def downgrade() -> None:
    op.execute("""
        do $$
        begin
          if not exists (select 1 from pg_roles where rolname = 'reading_app_api') then
            create role reading_app_api login noinherit nobypassrls;
          end if;
        end
        $$
    """)
    op.execute("grant authenticated to reading_app_api")
