import re
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

_API_ROLE = re.compile(r"reading_app_api(\.[a-z0-9]+)?")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    supabase_url: str = ""
    supabase_publishable_key: str = ""
    database_url: str = Field(default="", repr=False)
    cors_origins: str = "http://localhost:5173"

    @field_validator("supabase_publishable_key")
    @classmethod
    def _only_publishable_key(cls, v: str) -> str:
        if v and not v.startswith("sb_publishable_"):
            raise ValueError("SUPABASE_PUBLISHABLE_KEY には sb_publishable_ で始まるキーを指定する")
        return v

    @field_validator("database_url")
    @classmethod
    def _only_api_role(cls, v: str) -> str:
        if not v:
            raise ValueError("DATABASE_URL を設定する（reading_app_api ロールの接続文字列）")
        try:
            url = make_url(v)
        except (ArgumentError, ValueError):
            url = None
        # パスワードの @ を URL エンコードし忘れると、残りがホスト名やポートとして読まれる
        if url is None or "@" in (url.host or ""):
            raise ValueError("DATABASE_URL を読み取れない（パスワードの記号は URL エンコードする）")
        if not _API_ROLE.fullmatch(url.username or ""):
            raise ValueError("DATABASE_URL のユーザーには reading_app_api を指定する")
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        origins = (o.strip().rstrip("/") for o in self.cors_origins.split(","))
        return [o for o in origins if o]


@lru_cache
def get_settings() -> Settings:
    return Settings()
