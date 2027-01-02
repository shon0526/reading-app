import logging
import os
import uuid
from pathlib import Path
from urllib.parse import urlparse

import httpx
import pytest
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values, load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.config import get_settings

load_dotenv()

BACKEND_DIR = Path(__file__).resolve().parent.parent
os.environ.setdefault("DATABASE_URL", dotenv_values(BACKEND_DIR / ".env.example")["DATABASE_URL"])

USER_A = uuid.UUID("00000000-0000-0000-0000-00000000000a")
USER_B = uuid.UUID("00000000-0000-0000-0000-00000000000b")


@pytest.fixture(scope="session")
def admin_engine():
    url = os.environ["TEST_DATABASE_URL"]
    for name in ("TEST_DATABASE_URL", "DATABASE_URL"):
        if make_url(os.environ[name]).host not in ("127.0.0.1", "localhost"):
            pytest.exit(f"{name} はローカルの DB だけを指定できます", returncode=1)
    os.environ["MIGRATION_DATABASE_URL"] = url
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    command.upgrade(cfg, "head")
    for name, logger in logging.root.manager.loggerDict.items():
        if name.startswith(("app.", "sqlalchemy.")) and isinstance(logger, logging.Logger):
            logger.disabled = False

    engine = create_engine(url)
    with engine.begin() as conn:
        # psql の \password と同じ処理。平文のパスワードを DB のログに残さない
        conn.connection.driver_connection.pgconn.change_password(
            b"reading_app_api", make_url(os.environ["DATABASE_URL"]).password.encode())
        for uid, email in ((USER_A, "a@example.com"), (USER_B, "b@example.com")):
            conn.execute(
                text(
                    "insert into auth.users (id, aud, role, email) "
                    "values (:id, 'authenticated', 'authenticated', :email) "
                    "on conflict (id) do nothing"
                ),
                {"id": uid, "email": email},
            )
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_items(admin_engine):
    yield
    with admin_engine.begin() as conn:
        conn.execute(text("truncate public.items"))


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
