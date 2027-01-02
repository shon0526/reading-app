import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, OperationalError, ProgrammingError

from app import db
from app.auth import CurrentUser
from app.config import get_settings
from tests.conftest import USER_A, USER_B

A = CurrentUser(id=str(USER_A), access_token="")
B = CurrentUser(id=str(USER_B), access_token="")


@pytest.fixture
def one_connection(monkeypatch):
    engine = create_engine(get_settings().database_url, pool_size=1, max_overflow=0)
    monkeypatch.setattr(db, "get_engine", lambda: engine)
    yield engine
    engine.dispose()


def add_item(session, title="t"):
    return session.execute(
        text("insert into public.items (type, title) values ('book', :t) returning user_id"),
        {"t": title},
    ).scalar_one()


def titles(session):
    return session.execute(text("select title from public.items")).scalars().all()


def connection_state(executor):
    return executor.execute(
        text("select pg_backend_pid() as pid, current_user::text as role, "
             "coalesce(current_setting('request.jwt.claims', true), '') as claims, "
             "current_setting('statement_timeout') as statement_timeout")
    ).mappings().one()


def test_only_own_items_are_visible():
    with db.user_session(A) as session:
        assert add_item(session, "Aの本") == USER_A
    with db.user_session(B) as session:
        assert add_item(session, "Bの本") == USER_B

    with db.user_session(A) as session:
        assert titles(session) == ["Aの本"]
    with db.user_session(B) as session:
        assert titles(session) == ["Bの本"]


def test_items_are_denied_without_user_session():
    with db.get_engine().connect() as conn:
        with pytest.raises(ProgrammingError, match="permission denied for table items"):
            conn.execute(text("select * from public.items"))


@pytest.mark.parametrize("fails", [False, True], ids=["commit", "rollback"])
def test_user_does_not_remain_on_reused_connection(one_connection, fails):
    with one_connection.connect() as conn:
        before = connection_state(conn)
    assert before["role"] == "reading_app_api"
    assert before["claims"] == ""

    try:
        with db.user_session(A) as session:
            add_item(session, "Aの本")
            during = connection_state(session)
            if fails:
                raise RuntimeError
    except RuntimeError:
        pass
    assert during["pid"] == before["pid"]
    assert during["role"] == "authenticated"
    assert A.id in during["claims"]
    assert during["statement_timeout"] != before["statement_timeout"]

    with one_connection.connect() as conn:
        assert connection_state(conn) == before
        with pytest.raises(ProgrammingError, match="permission denied for table items"):
            conn.execute(text("select * from public.items"))

    with db.user_session(B) as session:
        assert connection_state(session)["pid"] == before["pid"]
        assert titles(session) == []
        assert add_item(session) == USER_B


def test_nothing_is_saved_when_exception_is_raised():
    with pytest.raises(RuntimeError):
        with db.user_session(A) as session:
            add_item(session)
            raise RuntimeError

    with db.user_session(A) as session:
        assert titles(session) == []


def test_slow_statement_is_canceled(monkeypatch):
    monkeypatch.setattr(db, "STATEMENT_TIMEOUT_MS", 50)
    with pytest.raises(OperationalError, match="statement timeout"):
        with db.user_session(A) as session:
            session.execute(text("select pg_sleep(5)"))


def test_errors_do_not_contain_bound_values():
    with pytest.raises(DBAPIError, match="division by zero") as e:
        with db.user_session(A) as session:
            session.execute(text("select 1 / 0, cast(:v as text)"), {"v": "private-memo"})
    assert "private-memo" not in str(e.value)
