import sys
from pathlib import Path

import httpx
from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ProgrammingError

API_ROLE = "reading_app_api"
READ_ITEMS = text("select 1 from public.items limit 0")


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


def check_api_db(raw_url: str) -> bool:
    try:
        url = make_url(raw_url)
    except Exception:
        url = None
    # パスワードの @ を URL エンコードし忘れると、残りがホスト名やポートとして読まれる
    if url is None or "@" in (url.host or ""):
        print("DATABASE_URL:")
        print("  NG 接続文字列を読み取れない（パスワードの記号は URL エンコードする）")
        return False
    print(f"DATABASE_URL: {url.username}@{url.host}:{url.port}/{url.database}")
    if (url.username or "").split(".")[0] != API_ROLE:
        print(f"  NG ユーザーが {API_ROLE} ではない")
        return False
    try:
        engine = create_engine(url, connect_args={"connect_timeout": 10})
        with engine.connect() as conn:
            if can_read_items(conn):
                print(f"  NG {API_ROLE} のままで items を読めてしまう")
                return False
            conn.execute(text("set local role authenticated"))
            conn.execute(READ_ITEMS)
        engine.dispose()
    except Exception as e:
        print(f"  NG {type(e).__name__}: {str(e).splitlines()[0]}")
        return False
    print("  OK (authenticated に切り替えたときだけ items を読める)")
    return True


def can_read_items(conn) -> bool:
    try:
        conn.execute(READ_ITEMS)
    except ProgrammingError as e:
        if e.orig.sqlstate != "42501":
            raise
        conn.rollback()
        return False
    return True


def check_data_api(supabase_url: str, key: str) -> bool:
    print(f"SUPABASE_URL + SUPABASE_PUBLISHABLE_KEY: {supabase_url}")
    if not (supabase_url and key):
        print("  NG 未設定")
        return False
    if not key.startswith("sb_publishable_"):
        print("  NG SUPABASE_PUBLISHABLE_KEY が sb_publishable_ で始まっていない")
        return False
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
    database_url = values.get("DATABASE_URL")
    if database_url:
        api_db_ok = check_api_db(database_url)
    else:
        print("DATABASE_URL: 未設定")
        api_db_ok = False
    api_ok = check_data_api(values.get("SUPABASE_URL", ""),
                            values.get("SUPABASE_PUBLISHABLE_KEY", ""))
    return 0 if db_ok and api_db_ok and api_ok else 1


if __name__ == "__main__":
    sys.exit(main())
