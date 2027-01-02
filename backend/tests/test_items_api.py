import json
import logging
import uuid
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError, InterfaceError, SQLAlchemyError
from sqlalchemy.orm import Session

from app import db, repository
from app.auth import SERVICE_UNAVAILABLE_MESSAGE
from app.config import get_settings
from app.main import app
from app.models import Item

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


@pytest.fixture
def use_engine(monkeypatch):
    engines = []

    def _use_engine(url=None, **options):
        engine = create_engine(url or get_settings().database_url, hide_parameters=True, **options)
        engines.append(engine)
        monkeypatch.setattr(db, "get_engine", lambda: engine)
        return engine

    yield _use_engine
    for engine in engines:
        engine.dispose()


def call(client, token, method, path="books"):
    headers = {**auth(token), "Origin": get_settings().cors_origin_list[0]}
    if method == "POST":
        return client.post(f"/api/{path}", json={"title": INPUT, "url": URL}, headers=headers)
    return client.get(f"/api/{path}/{uuid.uuid4()}", headers=headers)


def assert_safe_error(res, status, detail, token, caplog):
    assert res.status_code == status
    assert res.json() == {"detail": detail}
    assert res.headers["access-control-allow-origin"] == get_settings().cors_origin_list[0]
    database_url = get_settings().database_url
    for secret in (INTERNAL, INPUT, token, database_url, make_url(database_url).password):
        assert secret not in res.text
        assert secret not in caplog.text


def assert_db_error(res, status, logged, token, caplog):
    detail = {500: SERVER_ERROR, 503: SERVICE_UNAVAILABLE_MESSAGE}[status]
    assert_safe_error(res, status, detail, token, caplog)
    # ログはこの1行だけ。DB が返すメッセージ（行の値が入ることがある）はどこにも出さない
    assert caplog.messages == [f"DB error: {logged}"]


def terminate(admin_engine, conn):
    pid = conn.connection.driver_connection.info.backend_pid
    with admin_engine.connect() as admin:
        assert admin.execute(text("select pg_terminate_backend(:pid, 5000)"),
                             {"pid": pid}).scalar_one()


@pytest.mark.parametrize("method", ["POST", "GET"])
def test_connection_refused_is_503(client, use_engine, caplog, user_a, method):
    use_engine(make_url(get_settings().database_url).set(port=1))
    res = call(client, user_a[1], method)
    assert_db_error(res, 503, "OperationalError sqlstate=None", user_a[1], caplog)


@pytest.mark.parametrize("method", ["POST", "GET"])
def test_pool_timeout_is_503(client, use_engine, caplog, user_a, method):
    engine = use_engine(pool_size=1, max_overflow=0, pool_timeout=0.1)
    with engine.connect():
        res = call(client, user_a[1], method)
    assert_db_error(res, 503, "TimeoutError sqlstate=None", user_a[1], caplog)


@pytest.mark.parametrize("method", ["POST", "GET"])
def test_statement_timeout_is_503(client, admin_engine, monkeypatch, caplog, user_a, method):
    monkeypatch.setattr(db, "STATEMENT_TIMEOUT_MS", 100)
    with admin_engine.begin() as conn:
        conn.execute(text("lock table public.items in access exclusive mode"))
        res = call(client, user_a[1], method)
    assert_db_error(res, 503, "OperationalError sqlstate=57014", user_a[1], caplog)


@pytest.mark.parametrize("method", ["POST", "GET"])
def test_disconnect_is_503(client, admin_engine, use_engine, caplog, user_a, method):
    @event.listens_for(use_engine(), "before_cursor_execute")
    def disconnect(conn, cursor, statement, *args):
        if "public.items" in statement:
            terminate(admin_engine, conn)

    res = call(client, user_a[1], method)
    assert_db_error(res, 503, "OperationalError sqlstate=57P01", user_a[1], caplog)


def test_create_does_not_succeed_when_commit_fails(
    client, admin_engine, use_engine, caplog, user_a
):
    event.listen(use_engine(), "commit", lambda conn: terminate(admin_engine, conn))

    res = call(client, user_a[1], "POST")
    assert_db_error(res, 503, "OperationalError sqlstate=57P01", user_a[1], caplog)
    assert count_items(admin_engine) == 0


def test_check_violation_is_500(client, admin_engine, monkeypatch, caplog, user_a):
    # 入力チェックをすり抜けた値の代わり。DB のエラーには保存しようとした行の値が入る
    monkeypatch.setattr(repository, "Item", lambda **values: Item(**{**values, "type": "movie"}))
    res = call(client, user_a[1], "POST")
    assert_db_error(res, 500, "IntegrityError sqlstate=23514", user_a[1], caplog)
    assert count_items(admin_engine) == 0


def test_deleted_user_with_valid_token_is_500(client, admin_engine, caplog, sign_up):
    user_id, token = sign_up()
    with admin_engine.begin() as conn:
        conn.execute(text("delete from auth.users where id = :i"), {"i": user_id})
    res = call(client, token, "POST")
    assert_db_error(res, 500, "IntegrityError sqlstate=23503", token, caplog)
    assert user_id not in caplog.text


@pytest.mark.parametrize("method", ["POST", "GET"])
def test_permission_error_is_500(client, monkeypatch, caplog, user_a, method):
    @contextmanager
    def without_role(user):
        with Session(db.get_engine()) as session, session.begin():
            yield session

    monkeypatch.setattr(repository, "user_session", without_role)
    res = call(client, user_a[1], method)
    assert_db_error(res, 500, "ProgrammingError sqlstate=42501", user_a[1], caplog)


@pytest.mark.parametrize("method", ["POST", "GET"])
@pytest.mark.parametrize(
    "error, status",
    [
        (InterfaceError(INTERNAL, {"v": INPUT}, Exception(INTERNAL)), 503),
        (DBAPIError(INTERNAL, {"v": INPUT}, Exception(INTERNAL), connection_invalidated=True), 503),
        (DBAPIError(INTERNAL, {"v": INPUT}, Exception(INTERNAL)), 500),
        (SQLAlchemyError(INTERNAL), 500),
    ],
    ids=["interface", "invalidated", "dbapi", "sqlalchemy"],
)
def test_other_db_errors(client, monkeypatch, caplog, user_a, method, error, status):
    def broken(user):
        raise error

    monkeypatch.setattr(repository, "user_session", broken)
    res = call(client, user_a[1], method)
    assert_db_error(res, status, f"{type(error).__name__} sqlstate=None", user_a[1], caplog)


def test_unexpected_exception_is_500(client, monkeypatch, caplog, user_a):
    def broken(user):
        raise RuntimeError(f"{INTERNAL} {INPUT} {user.access_token}")

    monkeypatch.setattr(repository, "user_session", broken)
    with caplog.at_level(logging.ERROR):
        res = call(client, user_a[1], "POST")
    assert_safe_error(res, 500, SERVER_ERROR, user_a[1], caplog)
    assert "POST /api/books RuntimeError" in caplog.text
    assert "in broken" in caplog.text
