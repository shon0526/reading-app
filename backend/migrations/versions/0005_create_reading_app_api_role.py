"""create reading_app_api role

Revision ID: 0005
Revises: 0004
Create Date: 2027-01-02
"""
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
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


def downgrade() -> None:
    op.execute("drop role if exists reading_app_api")
