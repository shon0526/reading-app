"""DB 層のセキュリティテスト（RLS・権限・制約）。"""
import json

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError

from tests.conftest import USER_A, USER_B


def as_user(conn, user_id):
    """authenticated ロールに切り替え、ユーザーID を設定する。"""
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


def test_cannot_read_items_without_role_switch(api_engine):
    """ロールを切り替えていない API ロールでは items を参照できないこと。"""
    with api_engine.begin() as conn:
        with pytest.raises(ProgrammingError, match="permission denied"):
            conn.execute(text("select * from public.items"))


def test_cannot_write_items_without_role_switch(api_engine):
    """ロールを切り替えていない API ロールでは items に書き込めないこと。"""
    with api_engine.connect() as conn:
        with pytest.raises(ProgrammingError, match="permission denied"):
            conn.execute(
                text("insert into public.items (user_id, type, title, memo) "
                     "values (:u, 'book', 't', 'm')"),
                {"u": USER_A},
            )


def test_user_id_defaults_to_auth_uid(api_engine):
    """user_id を省略すると、ログイン中のユーザー ID（auth.uid()）が入ること。"""
    with api_engine.begin() as conn:
        as_user(conn, USER_A)
        row = insert_item(conn)
    assert row.user_id == USER_A


def test_other_users_items_are_not_listed(api_engine):
    """他のユーザーの items は一覧に出ず、自分の items だけが見えること。"""
    with api_engine.begin() as conn:
        as_user(conn, USER_A)
        insert_item(conn, title="Aの本")
    with api_engine.begin() as conn:
        as_user(conn, USER_B)
        assert conn.execute(text("select * from public.items")).all() == []
    with api_engine.begin() as conn:
        as_user(conn, USER_A)
        assert len(conn.execute(text("select * from public.items")).all()) == 1


def test_cannot_update_or_delete_other_users_items(api_engine):
    """他のユーザーの items は更新・削除できない（0 件扱い）こと。"""
    with api_engine.begin() as conn:
        as_user(conn, USER_A)
        item_id = insert_item(conn).id
    with api_engine.begin() as conn:
        as_user(conn, USER_B)
        upd = conn.execute(
            text("update public.items set title = 'hack' where id = :i"), {"i": item_id}
        )
        dele = conn.execute(text("delete from public.items where id = :i"), {"i": item_id})
        assert upd.rowcount == 0
        assert dele.rowcount == 0


def test_cannot_insert_with_other_users_user_id(api_engine):
    """他のユーザーの user_id を指定した登録は RLS で拒否されること。"""
    with api_engine.begin() as conn:
        as_user(conn, USER_A)
        with pytest.raises(DBAPIError, match="row-level security"):
            conn.execute(
                text("insert into public.items (user_id, type, title, memo) "
                     "values (:u, 'book', 't', 'm')"),
                {"u": USER_B},
            )


def test_cannot_change_user_id_to_other_user(api_engine):
    """自分の item の user_id を他のユーザーに書き換えられないこと。"""
    with api_engine.begin() as conn:
        as_user(conn, USER_A)
        item_id = insert_item(conn).id
    with api_engine.begin() as conn:
        as_user(conn, USER_A)
        with pytest.raises(DBAPIError, match="row-level security"):
            conn.execute(
                text("update public.items set user_id = :u where id = :i"),
                {"u": USER_B, "i": item_id},
            )


def test_no_items_visible_when_user_not_set(api_engine):
    """ユーザー ID（JWT クレーム）が未設定なら、items が 1 件も見えないこと。"""
    with api_engine.begin() as conn:
        as_user(conn, USER_A)
        insert_item(conn)
    with api_engine.begin() as conn:
        conn.execute(text("set local role authenticated"))
        assert conn.execute(text("select * from public.items")).all() == []


def test_api_role_has_no_bypassrls_or_superuser(admin_engine):
    """API ロールに RLS 回避・スーパーユーザー・権限継承が付いていないこと。"""
    with admin_engine.connect() as conn:
        row = conn.execute(
            text("select rolbypassrls, rolsuper, rolinherit from pg_roles "
                 "where rolname = 'reading_app_api'")
        ).one()
    assert (row.rolbypassrls, row.rolsuper, row.rolinherit) == (False, False, False)


def test_anon_cannot_access_items(admin_engine):
    """未ログイン（anon）ロールでは items にアクセスできないこと。"""
    with admin_engine.begin() as conn:
        conn.execute(text("set local role anon"))
        with pytest.raises(ProgrammingError, match="permission denied"):
            conn.execute(text("select * from public.items"))


def test_site_requires_url(api_engine):
    """type が site の場合、url が必須であること。"""
    with api_engine.begin() as conn:
        as_user(conn, USER_A)
        with pytest.raises(IntegrityError, match="site_requires_url"):
            insert_item(conn, type="site", url=None)


def test_book_allows_missing_url(api_engine):
    """type が book の場合、url なしでも登録できること。"""
    with api_engine.begin() as conn:
        as_user(conn, USER_A)
        insert_item(conn, type="book", url=None)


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
def test_invalid_values_rejected_by_check_constraint(api_engine, over):
    """不正な type・title・memo・url の値が CHECK 制約で拒否されること。"""
    with api_engine.begin() as conn:
        as_user(conn, USER_A)
        with pytest.raises(IntegrityError):
            insert_item(conn, **over)


def test_status_only_allows_defined_values(api_engine):
    """status には定義済みの値しか入れられないこと。"""
    with api_engine.begin() as conn:
        as_user(conn, USER_A)
        with pytest.raises(IntegrityError):
            conn.execute(
                text("insert into public.items (type, title, memo, status) "
                     "values ('book', 't', 'm', 'bogus')")
            )


def test_tags_limited_to_10(api_engine):
    """tags は 10 個までに制限されていること。"""
    with api_engine.begin() as conn:
        as_user(conn, USER_A)
        with pytest.raises(IntegrityError):
            conn.execute(
                text("insert into public.items (type, title, memo, tags) "
                     "values ('book', 't', 'm', :t)"),
                {"t": [f"t{i}" for i in range(11)]},
            )


def test_update_advances_updated_at(api_engine):
    """更新すると updated_at が進み、created_at は変わらないこと。"""
    with api_engine.begin() as conn:
        as_user(conn, USER_A)
        item_id = insert_item(conn).id
    with api_engine.begin() as conn:
        as_user(conn, USER_A)
        before = conn.execute(
            text("select created_at, updated_at from public.items where id = :i"),
            {"i": item_id},
        ).one()
        conn.execute(text("select pg_sleep(0.01)"))
        conn.execute(text("update public.items set title = 'new' where id = :i"), {"i": item_id})
    with api_engine.begin() as conn:
        as_user(conn, USER_A)
        after = conn.execute(
            text("select created_at, updated_at from public.items where id = :i"),
            {"i": item_id},
        ).one()
    assert after.created_at == before.created_at
    assert after.updated_at > before.updated_at
