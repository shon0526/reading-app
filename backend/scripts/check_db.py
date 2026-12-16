import sys
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

URL_KEYS = ("MIGRATION_DATABASE_URL", "DATABASE_URL")


def check(key: str, raw_url: str) -> bool:
    try:
        url = make_url(raw_url)
        print(f"{key}: {url.username}@{url.host}:{url.port}/{url.database}")
        engine = create_engine(url, connect_args={"connect_timeout": 10})
        with engine.begin() as conn:
            user = conn.execute(text("select current_user")).scalar_one()
            if key == "DATABASE_URL":
                conn.execute(text("set local role authenticated"))
        engine.dispose()
    except Exception as e:
        print(f"  NG {type(e).__name__}: {str(e).splitlines()[0]}")
        return False
    print(f"  OK ({user})")
    return True


def main() -> int:
    backend = Path(__file__).resolve().parent.parent
    env_file = backend / (sys.argv[1] if len(sys.argv) > 1 else ".env")
    if not env_file.is_file():
        print(f"{env_file} がありません")
        return 1
    values = dotenv_values(env_file)
    results = []
    for key in URL_KEYS:
        if values.get(key):
            results.append(check(key, values[key]))
        else:
            print(f"{key}: 未設定")
            results.append(False)
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
