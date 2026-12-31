from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    supabase_url: str = ""
    supabase_publishable_key: str = ""
    cors_origins: str = "http://localhost:5173"

    @field_validator("supabase_publishable_key")
    @classmethod
    def _only_publishable_key(cls, v: str) -> str:
        if v and not v.startswith("sb_publishable_"):
            raise ValueError("SUPABASE_PUBLISHABLE_KEY には sb_publishable_ で始まるキーを指定する")
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        origins = (o.strip().rstrip("/") for o in self.cors_origins.split(","))
        return [o for o in origins if o]


@lru_cache
def get_settings() -> Settings:
    return Settings()
