import json
import os
import sys
import uuid

import psycopg
from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv(usecwd=True))
url = os.environ["TEST_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
user_id = uuid.uuid4()

INSERT = (
    "insert into public.items (type, title, url, memo, status, tags) "
    "values (%(type)s, %(title)s, %(url)s, %(memo)s, %(status)s, %(tags)s)"
)

with psycopg.connect(url, autocommit=False) as conn:
    conn.execute(
        "insert into auth.users (id, aud, role, email) values (%s, 'authenticated', 'authenticated', %s)",
        (user_id, f"contract-{user_id}@example.test"),
    )
    conn.execute("set local role authenticated")
    conn.execute(
        "select set_config('request.jwt.claims', %s, true)",
        (json.dumps({"sub": str(user_id), "role": "authenticated"}),),
    )
    for line in sys.stdin:
        payload = json.loads(line)
        try:
            conn.execute("savepoint s")
            conn.execute(INSERT, payload)
            conn.execute("rollback to savepoint s")
            out = {"ok": True}
        except Exception as e:  # noqa: BLE001
            conn.execute("rollback to savepoint s")
            out = {"ok": False, "kind": type(e).__name__, "message": str(e).splitlines()[0]}
        print(json.dumps(out), flush=True)
    conn.rollback()
