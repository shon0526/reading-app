from app.config import Settings


def test_cors_origins_strip_trailing_slash():
    """CORS_ORIGINS の末尾の / を取り除き、ブラウザが送る Origin と一致させること。"""
    s = Settings(_env_file=None, cors_origins="https://a.workers.dev/, http://localhost:5173")
    assert s.cors_origin_list == ["https://a.workers.dev", "http://localhost:5173"]


def test_settings_load_from_env_without_env_file(monkeypatch, tmp_path):
    """.env がなくても、環境変数だけで設定を読み込めること（Render を想定）。"""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@h:5432/postgres")
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setenv("CORS_ORIGINS", "https://a.workers.dev")
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)
    s = Settings()
    assert s.database_url == "postgresql+psycopg://u:p@h:5432/postgres"
    assert s.supabase_url == "https://x.supabase.co"
    assert s.cors_origin_list == ["https://a.workers.dev"]
