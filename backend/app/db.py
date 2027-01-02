import json
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.config import get_settings

STATEMENT_TIMEOUT_MS = 10_000


@lru_cache
def get_engine() -> Engine:
    return create_engine(
        get_settings().database_url,
        pool_size=5,
        max_overflow=0,
        pool_timeout=10,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 10},
    )


# FastAPI の yield 依存関数にはしない。後処理がレスポンスの送信後に走り、
# commit に失敗しても成功を返してしまうため。
@contextmanager
def user_session(user: CurrentUser) -> Iterator[Session]:
    with Session(get_engine(), expire_on_commit=False) as session, session.begin():
        # すべてこのトランザクションの中だけで有効にし、接続を使い回しても残らないようにする
        session.execute(text("set local role authenticated"))
        session.execute(
            text("select set_config('request.jwt.claims', :claims, true), "
                 "set_config('statement_timeout', :timeout, true)"),
            {"claims": json.dumps({"sub": user.id, "role": "authenticated"}),
             "timeout": str(STATEMENT_TIMEOUT_MS)},
        )
        yield session
