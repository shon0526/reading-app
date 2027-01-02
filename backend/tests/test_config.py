import os
import subprocess
import sys
import traceback

import pytest
from pydantic import ValidationError

from app.config import Settings
from tests.conftest import BACKEND_DIR


def test_cors_origins_strip_trailing_slash():
    s = Settings(_env_file=None, cors_origins="https://a.workers.dev/, http://localhost:5173")
    assert s.cors_origin_list == ["https://a.workers.dev", "http://localhost:5173"]


def test_settings_load_from_env_without_env_file(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_abc")
    monkeypatch.setenv("CORS_ORIGINS", "https://a.workers.dev")
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)
    s = Settings()
    assert s.supabase_url == "https://x.supabase.co"
    assert s.supabase_publishable_key == "sb_publishable_abc"
    assert s.cors_origin_list == ["https://a.workers.dev"]


@pytest.mark.parametrize("key", ["sb_secret_abc", "eyJhbGciOiJIUzI1NiJ9.e30.x"])
def test_rejects_keys_other_than_publishable(key):
    with pytest.raises(ValidationError, match="sb_publishable_"):
        Settings(_env_file=None, supabase_publishable_key=key)


def database_url(user, password="s3cret-password", host="db.example.com:5432"):
    return f"postgresql+psycopg://{user}:{password}@{host}/postgres?sslmode=require"


@pytest.mark.parametrize("value", [{}, {"DATABASE_URL": ""}], ids=["unset", "empty"])
def test_app_does_not_start_without_database_url(tmp_path, value):
    env = {k: v for k, v in os.environ.items() if k != "DATABASE_URL"}
    # .env を読まないよう、別の場所で起動する
    res = subprocess.run([sys.executable, "-c", "import app.main"], cwd=tmp_path,
                         env={**env, "PYTHONPATH": str(BACKEND_DIR), **value},
                         capture_output=True, text=True)
    assert res.returncode != 0
    assert "DATABASE_URL を設定する" in res.stderr


@pytest.mark.parametrize("user", ["reading_app_api", "reading_app_api.abcdefghijklmnopqrst"])
def test_database_url_accepts_api_role(user):
    url = database_url(user)
    assert Settings(_env_file=None, database_url=url).database_url == url


@pytest.mark.parametrize(
    "url",
    [
        database_url("postgres"),
        database_url("postgres.abcdefghijklmnopqrst"),
        database_url("reading_app_api2"),
        database_url("reading_app_api."),
        database_url(""),
        database_url("reading_app_api", password="p@s3cret-password"),
        database_url("reading_app_api", password="p@x:s3cret-password"),
        "s3cret-password",
    ],
)
def test_rejects_invalid_database_url_without_leaking_it(url):
    with pytest.raises(ValidationError, match="DATABASE_URL") as e:
        Settings(_env_file=None, database_url=url)
    shown = "".join(traceback.format_exception(e.value)) + repr(e.value)
    assert "s3cret-password" not in shown


def test_repr_does_not_contain_database_url():
    s = Settings(_env_file=None, database_url=database_url("reading_app_api"))
    assert "s3cret-password" not in repr(s) + str(s)
