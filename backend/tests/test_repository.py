from contextlib import contextmanager

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import repository
from app.auth import CurrentUser
from app.schemas import BookIn
from tests.conftest import USER_A, USER_B

A = CurrentUser(id=str(USER_A), access_token="")
B = CurrentUser(id=str(USER_B), access_token="")


@pytest.fixture
def without_rls(admin_engine, monkeypatch):
    @contextmanager
    def session_without_rls(user):
        with Session(admin_engine, expire_on_commit=False) as session, session.begin():
            yield session

    monkeypatch.setattr(repository, "user_session", session_without_rls)


def test_only_own_items_are_found_without_rls(admin_engine, without_rls):
    item = repository.create_item(A, "book", BookIn(title="Aの本"))

    with admin_engine.connect() as conn:
        assert conn.execute(text("select user_id from public.items")).scalars().all() == [USER_A]
    assert repository.get_item(A, "book", item.id) == item
    assert repository.get_item(B, "book", item.id) is None
    assert repository.get_item(A, "site", item.id) is None
