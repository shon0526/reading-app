"""Supabase の Data API に project URL と publishable key で接続したときの振る舞い。"""
import uuid
from urllib.parse import urlparse

import httpx
import pytest
from sqlalchemy import text

from app.config import get_settings
from app.supabase import rest_client


@pytest.fixture(scope="session")
def supabase_url():
    s = get_settings()
    if urlparse(s.supabase_url).hostname not in ("127.0.0.1", "localhost"):
        pytest.exit("SUPABASE_URL はローカルの Supabase だけを指定できます", returncode=1)
    if not s.supabase_publishable_key:
        pytest.exit("SUPABASE_PUBLISHABLE_KEY を設定する（supabase status の PUBLISHABLE_KEY）",
                    returncode=1)
    return s.supabase_url


@pytest.fixture(scope="session")
def sign_up(admin_engine, supabase_url):
    """テスト用ユーザーを作ってアクセストークンを返す。終了時にユーザーを削除する。"""
    created = []

    def _sign_up() -> tuple[str, str]:
        res = httpx.post(
            f"{supabase_url}/auth/v1/signup",
            headers={"apikey": get_settings().supabase_publishable_key},
            json={"email": f"{uuid.uuid4()}@example.com", "password": "password-for-test"},
        )
        res.raise_for_status()
        body = res.json()
        created.append(body["user"]["id"])
        return body["user"]["id"], body["access_token"]

    yield _sign_up
    with admin_engine.begin() as conn:
        conn.execute(text("delete from auth.users where id = any(cast(:ids as uuid[]))"),
                     {"ids": created})


@pytest.fixture(scope="session")
def user_a(sign_up):
    return sign_up()


@pytest.fixture(scope="session")
def user_b(sign_up):
    return sign_up()


def create_item(token, **over):
    with rest_client(token) as c:
        res = c.post("/items", json={"type": "book", "title": "t", "memo": "m", **over},
                     headers={"Prefer": "return=representation"})
    res.raise_for_status()
    return res.json()[0]


def test_user_can_create_and_list_own_items(user_a):
    """ログインユーザーとして登録した item が、自分の user_id で保存され一覧に出ること。"""
    user_id, token = user_a
    item = create_item(token)
    assert item["user_id"] == user_id
    with rest_client(token) as c:
        assert [i["id"] for i in c.get("/items").json()] == [item["id"]]


def test_other_users_items_are_invisible_and_untouchable(user_a, user_b):
    """他のユーザーの item は一覧に出ず、更新・削除も 0 件になること。"""
    item = create_item(user_a[1])
    with rest_client(user_b[1]) as c:
        assert c.get("/items").json() == []
        q = {"id": f"eq.{item['id']}"}
        prefer = {"Prefer": "return=representation"}
        assert c.patch("/items", params=q, json={"title": "hack"}, headers=prefer).json() == []
        assert c.delete("/items", params=q, headers=prefer).json() == []
    with rest_client(user_a[1]) as c:
        assert c.get("/items", params={"select": "title"}).json() == [{"title": "t"}]


def test_cannot_insert_with_other_users_user_id(user_a, user_b):
    """他のユーザーの user_id を指定した登録は RLS で拒否されること。"""
    with rest_client(user_a[1]) as c:
        res = c.post("/items", json={"user_id": user_b[0], "type": "book",
                                     "title": "t", "memo": "m"})
    assert res.status_code == 403
    assert res.json()["code"] == "42501"


def test_publishable_key_alone_cannot_read_items(supabase_url):
    """ユーザーのトークンなし（publishable key だけ）では items を読めないこと。"""
    res = httpx.get(f"{supabase_url}/rest/v1/items",
                    headers={"apikey": get_settings().supabase_publishable_key})
    assert res.status_code == 401
    assert res.json()["code"] == "42501"


def test_forged_token_is_rejected(user_a):
    """署名を改ざんしたトークンは拒否されること。"""
    with rest_client(user_a[1][:-2] + "xx") as c:
        res = c.get("/items")
    assert res.status_code == 401
