import sys
from pathlib import Path

import httpx
from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


def check_migration_db(raw_url: str) -> bool:
    try:
        url = make_url(raw_url)
        print(f"MIGRATION_DATABASE_URL: {url.username}@{url.host}:{url.port}/{url.database}")
        engine = create_engine(url, connect_args={"connect_timeout": 10})
        with engine.connect() as conn:
            user = conn.execute(text("select current_user")).scalar_one()
        engine.dispose()
    except Exception as e:
        print(f"  NG {type(e).__name__}: {str(e).splitlines()[0]}")
        return False
    print(f"  OK ({user})")
    return True


def check_data_api(supabase_url: str, key: str) -> bool:
    """publishable key で Data API に届き、ログインなしでは public の表を読めないことを確かめる。"""
    print(f"SUPABASE_URL + SUPABASE_PUBLISHABLE_KEY: {supabase_url}")
    if not (supabase_url and key):
        print("  NG 未設定")
        return False
    if not key.startswith("sb_publishable_"):
        print("  NG SUPABASE_PUBLISHABLE_KEY が sb_publishable_ で始まっていない")
        return False
    # すべての表を確かめてから結果を返す（1つ目の NG で止めない）
    return all([check_table_is_closed(supabase_url, key, table)
                for table in ("items", "alembic_version")])


def check_table_is_closed(supabase_url: str, key: str, table: str) -> bool:
    try:
        res = httpx.get(f"{supabase_url.rstrip('/')}/rest/v1/{table}", params={"limit": 0},
                        headers={"apikey": key}, timeout=10)
        body = res.json()
    except Exception as e:
        print(f"  NG {table}: {type(e).__name__}: {str(e).splitlines()[0]}")
        return False
    # 42501（anon には表の権限がない）が返れば、キーが通り DB まで届いている
    if res.status_code == 401 and isinstance(body, dict) and body.get("code") == "42501":
        print(f"  OK (ログインなしでは {table} を読めない)")
        return True
    print(f"  NG {table}: {res.status_code}: {body}")
    return False


def main() -> int:
    backend = Path(__file__).resolve().parent.parent
    env_file = backend / (sys.argv[1] if len(sys.argv) > 1 else ".env")
    if not env_file.is_file():
        print(f"{env_file} がありません")
        return 1
    values = dotenv_values(env_file)
    migration_url = values.get("MIGRATION_DATABASE_URL")
    if migration_url:
        db_ok = check_migration_db(migration_url)
    else:
        print("MIGRATION_DATABASE_URL: 未設定")
        db_ok = False
    api_ok = check_data_api(values.get("SUPABASE_URL", ""),
                            values.get("SUPABASE_PUBLISHABLE_KEY", ""))
    return 0 if db_ok and api_ok else 1


if __name__ == "__main__":
    sys.exit(main())
