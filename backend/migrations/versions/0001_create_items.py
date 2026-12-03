"""create items

Revision ID: 0001
Revises:
Create Date: 2026-11-23
"""
from alembic import op
from sqlalchemy import (
    TIMESTAMP,
    CheckConstraint,
    Column,
    ForeignKeyConstraint,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "items",
        Column("id", UUID(as_uuid=True), primary_key=True,
                  server_default=text("gen_random_uuid()")),
        Column("user_id", UUID(as_uuid=True), nullable=False,
                  server_default=text("auth.uid()")),
        Column("type", Text, nullable=False),
        Column("title", Text, nullable=False),
        Column("url", Text),
        Column("memo", Text, nullable=False),
        Column("status", Text),
        Column("tags", ARRAY(Text), nullable=False,
                  server_default=text("'{}'")),
        Column("created_at", TIMESTAMP(timezone=True), nullable=False,
                  server_default=text("now()")),
        Column("updated_at", TIMESTAMP(timezone=True), nullable=False,
                  server_default=text("now()")),
        ForeignKeyConstraint(["user_id"], ["auth.users.id"], ondelete="CASCADE"),
        CheckConstraint("type in ('book', 'site')", name="items_type_check"),
        CheckConstraint("char_length(title) between 1 and 200", name="items_title_check"),
        CheckConstraint(
            "url is null or (url ~ '^https?://' and char_length(url) <= 2048)",
            name="items_url_check"),
        CheckConstraint("char_length(memo) between 1 and 10000", name="items_memo_check"),
        CheckConstraint(
            "status is null or status in ('want_to_read', 'reading', 'done')",
            name="items_status_check"),
        CheckConstraint("cardinality(tags) <= 10", name="items_tags_check"),
        CheckConstraint("type <> 'site' or url is not null", name="site_requires_url"),
        schema="public",
    )
    op.create_index(
        "items_user_type_created_idx", "items",
        ["user_id", "type", text("created_at desc")], schema="public")

    op.execute("""
        create function public.set_updated_at() returns trigger
        language plpgsql set search_path = '' as $$
        begin
          new.updated_at = now();
          return new;
        end;
        $$
    """)
    op.execute("""
        create trigger items_set_updated_at
          before update on public.items
          for each row execute function public.set_updated_at()
    """)

    op.execute("alter table public.items enable row level security")
    op.execute("""
        create policy items_select_own on public.items
          for select to authenticated using (user_id = (select auth.uid()))
    """)
    op.execute("""
        create policy items_insert_own on public.items
          for insert to authenticated with check (user_id = (select auth.uid()))
    """)
    op.execute("""
        create policy items_update_own on public.items
          for update to authenticated
          using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()))
    """)
    op.execute("""
        create policy items_delete_own on public.items
          for delete to authenticated using (user_id = (select auth.uid()))
    """)

    op.execute("revoke all on public.items from anon")
    op.execute("grant select, insert, update, delete on public.items to authenticated")

    # パスワードは別途手作業で設定する（マイグレーションには書かない）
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
    op.execute("revoke authenticated from reading_app_api")
    # ロール自体は他の DB 権限を持つ可能性があるため削除しない
    op.execute("drop policy items_delete_own on public.items")
    op.execute("drop policy items_update_own on public.items")
    op.execute("drop policy items_insert_own on public.items")
    op.execute("drop policy items_select_own on public.items")
    op.execute("drop trigger items_set_updated_at on public.items")
    op.execute("drop function public.set_updated_at()")
    op.drop_index("items_user_type_created_idx", table_name="items", schema="public")
    op.drop_table("items", schema="public")
