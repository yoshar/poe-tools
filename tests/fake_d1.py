"""A stand-in for Cloudflare D1 behind the Worker, with the limits that matter here: 100 values and 100 KB per statement,
2 MB per value, no temporary tables, one batch or read at a time. `python -m pytest` with TEST_D1=1 runs every test against it.
"""
import json
import sqlite3
import threading

import httpx

MAX_VALUE = 2_000_000


class FakeD1:
    def __init__(self):
        self.db = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.set_authorizer(lambda _action, _a, _b, database, _by: sqlite3.SQLITE_DENY if database == "temp" else sqlite3.SQLITE_OK)
        self.lock = threading.Lock()
        self.requests: list[str] = []

    def _run(self, statement: dict) -> sqlite3.Cursor:
        sql, params = statement["sql"], statement["params"]
        if len(params) > 100:
            raise sqlite3.OperationalError("too many SQL variables")
        if len(sql.encode()) > 100_000:
            raise sqlite3.OperationalError("statement too long")
        if any(isinstance(p, str) and len(p.encode()) > MAX_VALUE for p in params):
            raise sqlite3.OperationalError("string or blob too big")
        return self.db.execute(sql, [float(p) if isinstance(p, int) and abs(p) > 2**53 else p for p in params])

    def handle(self, request: httpx.Request) -> httpx.Response:
        statements = json.loads(request.content)
        with self.lock:
            self.requests.append(request.url.path)
            try:
                if request.url.path == "/read":
                    (one,) = statements
                    cur = self._run(one)
                    rows = [[int(v) if isinstance(v, float) and v.is_integer() else v for v in row] for row in cur]
                    return httpx.Response(200, json=[[d[0] for d in cur.description or []], *rows])
                self.db.execute("BEGIN")
                try:
                    for s in statements:
                        self._run(s)
                    self.db.execute("COMMIT")
                except BaseException:
                    self.db.execute("ROLLBACK")
                    raise
                return httpx.Response(200, json=[])
            except sqlite3.Error as exc:
                return httpx.Response(500, text=f"D1_ERROR: {exc}: SQLITE_ERROR")
