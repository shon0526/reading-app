import json

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError

from tests.conftest import USER_A, USER_B


def as_user(conn, user_id):
    conn.execute(text("set local role authenticated"))
    conn.execute(
        text("select set_config('request.jwt.claims', :c, true)"),
        {"c": json.dumps({"sub": str(user_id), "role": "authenticated"})},
    )


def insert_item(conn, **over):
    params = {"type": "book", "title": "t", "url": None, "memo": "m", **over}
    return conn.execute(
        text(
            "insert into public.items (type, title, url, memo) "
            "values (:type, :title, :url, :memo) returning id, user_id"
        ),
        params,
    ).one()


def test_user_id_defaults_to_auth_uid(admin_engine):
    with admin_engine.begin() as conn:
        as_user(conn, USER_A)
        row = insert_item(conn)
    assert row.user_id == USER_A


def test_other_users_items_are_not_listed(admin_engine):
    with admin_engine.begin() as conn:
        as_user(conn, USER_A)
        insert_item(conn, title="Aの本")
    with admin_engine.begin() as conn:
        as_user(conn, USER_B)
        assert conn.execute(text("select * from public.items")).all() == []
    with admin_engine.begin() as conn:
        as_user(conn, USER_A)
        assert len(conn.execute(text("select * from public.items")).all()) == 1


def test_cannot_update_or_delete_other_users_items(admin_engine):
    with admin_engine.begin() as conn:
        as_user(conn, USER_A)
        item_id = insert_item(conn).id
    with admin_engine.begin() as conn:
        as_user(conn, USER_B)
        upd = conn.execute(
            text("update public.items set title = 'hack' where id = :i"), {"i": item_id}
        )
        dele = conn.execute(text("delete from public.items where id = :i"), {"i": item_id})
        assert upd.rowcount == 0
        assert dele.rowcount == 0


def test_cannot_insert_with_other_users_user_id(admin_engine):
    with admin_engine.begin() as conn:
        as_user(conn, USER_A)
        with pytest.raises(DBAPIError, match="row-level security"):
            conn.execute(
                text("insert into public.items (user_id, type, title, memo) "
                     "values (:u, 'book', 't', 'm')"),
                {"u": USER_B},
            )


def test_cannot_change_user_id_to_other_user(admin_engine):
    with admin_engine.begin() as conn:
        as_user(conn, USER_A)
        item_id = insert_item(conn).id
    with admin_engine.begin() as conn:
        as_user(conn, USER_A)
        with pytest.raises(DBAPIError, match="row-level security"):
            conn.execute(
                text("update public.items set user_id = :u where id = :i"),
                {"u": USER_B, "i": item_id},
            )


def test_no_items_visible_when_user_not_set(admin_engine):
    with admin_engine.begin() as conn:
        as_user(conn, USER_A)
        insert_item(conn)
    with admin_engine.begin() as conn:
        conn.execute(text("set local role authenticated"))
        assert conn.execute(text("select * from public.items")).all() == []


def test_api_role_can_only_login(admin_engine):
    with admin_engine.connect() as conn:
        role = conn.execute(
            text("select rolcanlogin, rolsuper, rolbypassrls, rolinherit, "
                 "rolcreaterole, rolcreatedb from pg_roles "
                 "where rolname = 'reading_app_api'")
        ).mappings().one()
    assert dict(role) == {
        "rolcanlogin": True, "rolsuper": False, "rolbypassrls": False,
        "rolinherit": False, "rolcreaterole": False, "rolcreatedb": False}


def test_api_role_can_only_switch_to_authenticated(admin_engine):
    with admin_engine.connect() as conn:
        assert conn.execute(
            text("select r.rolname, m.set_option, m.inherit_option, m.admin_option "
                 "from pg_auth_members m join pg_roles r on r.oid = m.roleid "
                 "where m.member = (select oid from pg_roles "
                 "where rolname = 'reading_app_api')")
        ).all() == [("authenticated", True, False, False)]


@pytest.mark.parametrize("table", ["public.items", "public.alembic_version"])
def test_api_role_has_no_direct_table_privileges(admin_engine, table):
    with admin_engine.connect() as conn:
        assert table_privileges(conn, table, "reading_app_api") == set()


def test_anon_cannot_access_items(admin_engine):
    with admin_engine.begin() as conn:
        conn.execute(text("set local role anon"))
        with pytest.raises(ProgrammingError, match="permission denied"):
            conn.execute(text("select * from public.items"))


def table_privileges(conn, table, role):
    return set(conn.execute(
        text("select a.privilege_type from pg_class c, aclexplode(c.relacl) a "
             "where c.oid = cast(:t as regclass) and a.grantee = cast(:r as regrole)"),
        {"t": table, "r": role},
    ).scalars())


def test_rls_is_enabled_on_all_public_tables(admin_engine):
    with admin_engine.connect() as conn:
        assert conn.execute(
            text("select relname from pg_class "
                 "where relnamespace = 'public'::regnamespace "
                 "and relkind in ('r', 'p') and not relrowsecurity")
        ).scalars().all() == []


@pytest.mark.parametrize("role", ["anon", "authenticated"])
def test_api_roles_have_no_privileges_on_alembic_version(admin_engine, role):
    with admin_engine.connect() as conn:
        assert table_privileges(conn, "public.alembic_version", role) == set()


def test_authenticated_has_only_crud_on_items(admin_engine):
    with admin_engine.connect() as conn:
        assert table_privileges(conn, "public.items", "authenticated") == {
            "SELECT", "INSERT", "UPDATE", "DELETE"}


@pytest.mark.parametrize("role", ["anon", "authenticated"])
def test_new_public_tables_are_not_exposed_by_default(admin_engine, role):
    with admin_engine.connect() as conn:
        conn.execute(text("create table public.privilege_probe (id int)"))
        assert table_privileges(conn, "public.privilege_probe", role) == set()


def test_site_requires_url(admin_engine):
    with admin_engine.begin() as conn:
        as_user(conn, USER_A)
        with pytest.raises(IntegrityError, match="site_requires_url"):
            insert_item(conn, type="site", url=None)


def test_book_allows_missing_url(admin_engine):
    with admin_engine.begin() as conn:
        as_user(conn, USER_A)
        insert_item(conn, type="book", url=None)


def test_allows_missing_memo(admin_engine):
    with admin_engine.begin() as conn:
        as_user(conn, USER_A)
        insert_item(conn, memo=None)


@pytest.mark.parametrize(
    "over",
    [
        {"type": "movie"},
        {"title": ""},
        {"title": "a" * 201},
        {"memo": ""},
        {"memo": "a" * 10001},
        {"url": "javascript:alert(1)"},
        {"url": "https://example.com/" + "a" * 2048},
    ],
)
def test_invalid_values_rejected_by_check_constraint(admin_engine, over):
    with admin_engine.begin() as conn:
        as_user(conn, USER_A)
        with pytest.raises(IntegrityError):
            insert_item(conn, **over)


def test_status_only_allows_defined_values(admin_engine):
    with admin_engine.begin() as conn:
        as_user(conn, USER_A)
        with pytest.raises(IntegrityError):
            conn.execute(
                text("insert into public.items (type, title, memo, status) "
                     "values ('book', 't', 'm', 'bogus')")
            )


def test_tags_limited_to_10(admin_engine):
    with admin_engine.begin() as conn:
        as_user(conn, USER_A)
        with pytest.raises(IntegrityError):
            conn.execute(
                text("insert into public.items (type, title, memo, tags) "
                     "values ('book', 't', 'm', :t)"),
                {"t": [f"t{i}" for i in range(11)]},
            )


def test_update_advances_updated_at(admin_engine):
    with admin_engine.begin() as conn:
        as_user(conn, USER_A)
        item_id = insert_item(conn).id
    with admin_engine.begin() as conn:
        as_user(conn, USER_A)
        before = conn.execute(
            text("select created_at, updated_at from public.items where id = :i"),
            {"i": item_id},
        ).one()
        conn.execute(text("select pg_sleep(0.01)"))
        conn.execute(text("update public.items set title = 'new' where id = :i"), {"i": item_id})
    with admin_engine.begin() as conn:
        as_user(conn, USER_A)
        after = conn.execute(
            text("select created_at, updated_at from public.items where id = :i"),
            {"i": item_id},
        ).one()
    assert after.created_at == before.created_at
    assert after.updated_at > before.updated_at
