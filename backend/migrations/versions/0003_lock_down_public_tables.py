"""lock down public tables

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-30
"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Alembic が自動で作る表。ポリシーを作らないので、Data API からは一切操作できない
    # （postgres は所有者なので、マイグレーションには影響しない）
    op.execute("alter table public.alembic_version enable row level security")
    op.execute("revoke all on public.alembic_version from anon, authenticated")

    # Supabase の既定権限で付いた TRUNCATE（RLS の対象外）などを外し、CRUD だけにする
    op.execute("revoke all on public.items from authenticated")
    op.execute("grant select, insert, update, delete on public.items to authenticated")

    # 今後 public に作る表へ、Data API のロールの権限が自動で付かないようにする
    op.execute("""
        alter default privileges for role postgres in schema public
          revoke all on tables from anon, authenticated
    """)


def downgrade() -> None:
    op.execute("""
        alter default privileges for role postgres in schema public
          grant all on tables to anon, authenticated
    """)
    op.execute("grant all on public.items to authenticated")
    op.execute("grant all on public.alembic_version to anon, authenticated")
    op.execute("alter table public.alembic_version disable row level security")
