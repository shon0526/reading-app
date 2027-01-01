import httpx
import pytest

from app.config import get_settings
from app.supabase import rest_client


def create_item(token, **over):
    with rest_client(token) as c:
        res = c.post("/items", json={"type": "book", "title": "t", "memo": "m", **over},
                     headers={"Prefer": "return=representation"})
    res.raise_for_status()
    return res.json()[0]


def test_user_can_create_and_list_own_items(user_a):
    user_id, token = user_a
    item = create_item(token)
    assert item["user_id"] == user_id
    with rest_client(token) as c:
        assert [i["id"] for i in c.get("/items").json()] == [item["id"]]


def test_other_users_items_are_invisible_and_untouchable(user_a, user_b):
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
    with rest_client(user_a[1]) as c:
        res = c.post("/items", json={"user_id": user_b[0], "type": "book",
                                     "title": "t", "memo": "m"})
    assert res.status_code == 403
    assert res.json()["code"] == "42501"


@pytest.mark.parametrize("table", ["items", "alembic_version"])
def test_publishable_key_alone_cannot_read_tables(supabase_url, table):
    res = httpx.get(f"{supabase_url}/rest/v1/{table}",
                    headers={"apikey": get_settings().supabase_publishable_key})
    assert res.status_code == 401
    assert res.json()["code"] == "42501"


def test_forged_token_is_rejected(user_a):
    with rest_client(user_a[1][:-2] + "xx") as c:
        res = c.get("/items")
    assert res.status_code == 401
