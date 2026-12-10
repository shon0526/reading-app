"""Line protocol bridge: stdin JSON lines in, stdout JSON lines out.

in : {"type": "book"|"site", "title": str, "url": str|None, "memo": str,
      "status": str|None, "tags": [str]}
out: {"ok": true} or {"ok": false, "kind": "<exception class>", "message": "<first line>"}

Each payload is inserted into public.items exactly as the backend will (psycopg driver, role
`authenticated`, auth.uid() from request.jwt.claims) inside a SAVEPOINT. The outer transaction,
including the fixture auth user, is always rolled back: nothing is ever committed.
Run it with the backend's virtualenv: `cd backend && uv run python <this file>`.
"""
import json
import os
import sys
import uuid

import psycopg
from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv(usecwd=True))  # cwd is backend/, where .env lives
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
        except Exception as e:  # noqa: BLE001 - every rejection is a data point
            conn.execute("rollback to savepoint s")
            out = {"ok": False, "kind": type(e).__name__, "message": str(e).splitlines()[0]}
        print(json.dumps(out), flush=True)
    conn.rollback()
