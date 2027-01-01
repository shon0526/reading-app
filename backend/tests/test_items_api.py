import json
import logging
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import repository
from app.auth import SERVICE_UNAVAILABLE_MESSAGE
from app.config import get_settings
from app.main import app

NOT_FOUND = "データが見つかりません"
SERVER_ERROR = "サーバーエラーが発生しました"
OUT_KEYS = {"id", "title", "url", "memo", "status", "tags", "created_at", "updated_at"}
KINDS = [("books", "book"), ("sites", "site")]
URL = "https://example.com/page"


@pytest.fixture
def client():
    return TestClient(app)


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def count_items(admin_engine):
    with admin_engine.connect() as conn:
        return conn.execute(text("select count(*) from public.items")).scalar_one()


def post(client, token, path, body):
    return client.post(f"/api/{path}", content=json.dumps(body),
                       headers={**auth(token), "Content-Type": "application/json"})


@pytest.mark.parametrize("path, item_type", KINDS)
@pytest.mark.parametrize(
    "extra",
    [{}, {"url": URL, "memo": "メモ", "status": "reading", "tags": ["a", "b"]}],
    ids=["minimal", "full"],
)
def test_create_and_get(client, admin_engine, user_a, path, item_type, extra):
    user_id, token = user_a
    body = {"title": "題名", **extra}
    if item_type == "site":
        body.setdefault("url", URL)

    created = post(client, token, path, body)

    assert created.status_code == 201
    item = created.json()
    assert set(item) == OUT_KEYS
    expected = {"url": None, "memo": None, "status": None, "tags": [], **body}
    assert {k: item[k] for k in expected} == expected

    fetched = client.get(f"/api/{path}/{item['id']}", headers=auth(token))
    assert fetched.status_code == 200
    assert fetched.json() == item

    with admin_engine.connect() as conn:
        row = conn.execute(text("select user_id, type from public.items where id = :i"),
                           {"i": item["id"]}).one()
    assert (str(row.user_id), row.type) == (user_id, item_type)


def assert_not_found(res):
    assert res.status_code == 404
    assert res.json() == {"detail": NOT_FOUND}


@pytest.mark.parametrize("path, item_type", KINDS)
def test_get_not_found(client, user_a, user_b, path, item_type):
    item_id = post(client, user_a[1], path, {"title": "t", "url": URL}).json()["id"]
    other_path = "sites" if path == "books" else "books"

    assert_not_found(client.get(f"/api/{path}/{uuid.uuid4()}", headers=auth(user_a[1])))
    assert_not_found(client.get(f"/api/{path}/{item_id}", headers=auth(user_b[1])))
    assert_not_found(client.get(f"/api/{other_path}/{item_id}", headers=auth(user_a[1])))


def assert_422(res):
    assert res.status_code == 422
    detail = res.json()["detail"]
    assert detail
    assert all(set(e) == {"type", "loc", "msg"} for e in detail)
    return detail


@pytest.mark.parametrize("path", ["books", "sites"])
def test_get_with_invalid_id(client, user_a, path):
    assert_422(client.get(f"/api/{path}/abc", headers=auth(user_a[1])))


@pytest.mark.parametrize(
    "path, body, msg",
    [
        ("books", {"title": "t", "user_id": str(uuid.uuid4())}, None),
        ("books", {"title": "t", "id": str(uuid.uuid4())}, None),
        ("books", {"title": "t", "type": "site"}, None),
        ("sites", {"title": "t"}, None),
        ("sites", {"title": "t", "url": ""}, "URLを入力してください"),
        ("books", {"title": " "}, "タイトルを入力してください"),
        ("books", {"title": "a\ud800"}, None),
        ("books", {"title": "t", "memo": "a\udfff"}, None),
        ("books", {"title": "t", "a\ud800": 1}, None),
        ("books", {"title": "t", "\udfff": "\ud800"}, None),
    ],
    ids=["user_id", "id", "type", "site-no-url", "site-empty-url", "blank-title",
         "surrogate-title", "surrogate-memo", "surrogate-key", "surrogate-key-and-value"],
)
def test_invalid_input(client, admin_engine, user_a, path, body, msg):
    detail = assert_422(post(client, user_a[1], path, body))
    if msg:
        assert msg in [e["msg"] for e in detail]
    assert count_items(admin_engine) == 0


def tamper(token):
    head, payload, signature = token.split(".")
    i = len(signature) // 2
    replacement = "A" if signature[i] != "A" else "B"
    return f"{head}.{payload}.{signature[:i]}{replacement}{signature[i + 1:]}"


@pytest.mark.parametrize("path", ["books", "sites"])
def test_unauthorized(client, admin_engine, user_a, path):
    for headers in ({}, auth(tamper(user_a[1]))):
        body = {"title": "t", "url": URL}
        assert client.post(f"/api/{path}", json=body, headers=headers).status_code == 401
        assert client.get(f"/api/{path}/{uuid.uuid4()}", headers=headers).status_code == 401
    assert count_items(admin_engine) == 0


INTERNAL = "internal-detail"
INPUT = "input-value"


def data_api(monkeypatch, handler):
    monkeypatch.setattr(
        repository, "rest_client",
        lambda token: httpx.Client(base_url="http://data.test",
                                   transport=httpx.MockTransport(handler)),
    )


def reply(status, **kwargs):
    return lambda request: httpx.Response(status, **kwargs)


def error_reply(status, code="42501"):
    return reply(status, json={"code": code, "message": INTERNAL, "details": INPUT,
                               "hint": INTERNAL})


def failing(exception):
    def handler(request):
        raise exception(INTERNAL, request=request)

    return handler


def call(client, token, method, path="books"):
    headers = {**auth(token), "Origin": get_settings().cors_origin_list[0]}
    if method == "POST":
        return client.post(f"/api/{path}", json={"title": INPUT, "url": URL}, headers=headers)
    return client.get(f"/api/{path}/{uuid.uuid4()}", headers=headers)


def assert_safe_error(res, status, detail, token, caplog):
    assert res.status_code == status
    assert res.json() == {"detail": detail}
    assert res.headers["access-control-allow-origin"] == get_settings().cors_origin_list[0]
    for secret in (INTERNAL, INPUT, token):
        assert secret not in res.text
        assert secret not in caplog.text


@pytest.mark.parametrize("method", ["POST", "GET"])
@pytest.mark.parametrize(
    "handler, logged",
    [
        (error_reply(401, "PGRST301"), "status=401 code=PGRST301"),
        (error_reply(403), "status=403 code=42501"),
        (error_reply(400, "23514"), "status=400 code=23514"),
        (reply(400, text=INTERNAL), "status=400 code=None"),
        (reply(404, json=[INTERNAL]), "status=404 code=None"),
    ],
    ids=["401", "403", "400", "not-json", "not-object"],
)
def test_data_api_4xx_is_500(client, monkeypatch, caplog, user_a, method, handler, logged):
    data_api(monkeypatch, handler)
    res = call(client, user_a[1], method)
    assert_safe_error(res, 500, SERVER_ERROR, user_a[1], caplog)
    assert logged in caplog.text


@pytest.mark.parametrize("method", ["POST", "GET"])
@pytest.mark.parametrize(
    "handler, logged",
    [
        (error_reply(500, "XX000"), "status=500 code=XX000"),
        (error_reply(503, "PGRST000"), "status=503 code=PGRST000"),
        (reply(502, text=INTERNAL), "status=502 code=None"),
        (failing(httpx.ConnectError), "ConnectError"),
        (failing(httpx.ReadTimeout), "ReadTimeout"),
    ],
    ids=["500", "503", "502-html", "connect", "timeout"],
)
def test_data_api_unavailable_is_503(client, monkeypatch, caplog, user_a, method, handler, logged):
    data_api(monkeypatch, handler)
    res = call(client, user_a[1], method)
    assert_safe_error(res, 503, SERVICE_UNAVAILABLE_MESSAGE, user_a[1], caplog)
    assert logged in caplog.text


@pytest.mark.parametrize(
    "method, handler",
    [
        ("GET", reply(200, text=INTERNAL)),
        ("GET", reply(200, json={})),
        ("GET", reply(200, json=[{"title": INTERNAL}])),
        ("POST", reply(201, text=INTERNAL)),
        ("POST", reply(201, json=[])),
    ],
    ids=["get-not-json", "get-not-list", "get-missing-fields", "post-not-json", "post-empty"],
)
def test_broken_success_body_is_500(client, monkeypatch, caplog, user_a, method, handler):
    data_api(monkeypatch, handler)
    res = call(client, user_a[1], method)
    assert_safe_error(res, 500, SERVER_ERROR, user_a[1], caplog)


def test_unexpected_exception_is_500(client, monkeypatch, caplog, user_a):
    def broken(token):
        raise RuntimeError(f"{INTERNAL} {INPUT} {token}")

    monkeypatch.setattr(repository, "rest_client", broken)
    with caplog.at_level(logging.ERROR):
        res = call(client, user_a[1], "POST")
    assert_safe_error(res, 500, SERVER_ERROR, user_a[1], caplog)
    assert "POST /api/books RuntimeError" in caplog.text
    assert "in broken" in caplog.text
