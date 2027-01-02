"""Lets SQLAlchemy use a Cloudflare D1 database, which is SQLite without a normal connection.

The container sends SQL over plain HTTP to a made-up hostname; Cloudflare hands those requests to the `Database` class in
cloudflare/worker.ts, which runs them on D1. Nothing outside the container can reach it.

D1 has no open transactions, only batches that succeed or fail as a whole. So writes are held back and sent together as one
batch at commit, and a rollback just drops them. A read sends the held writes first when there are any, which splits the
transaction in two: write first, then commit, wherever half a change would hurt. Ids are given out by the app (app/db.py),
because D1 can't tell them before the batch runs.
"""
import json
import re
import sqlite3
from itertools import count

import httpx
from sqlalchemy import types
from sqlalchemy.dialects import registry
from sqlalchemy.dialects.sqlite.base import SQLiteDialect
from sqlalchemy.pool import NullPool

apilevel, threadsafety, paramstyle = "2.0", 1, "qmark"
sqlite_version_info = (3, 45, 0)
sqlite_version = "3.45.0"
# The usual DB-API errors, so SQLAlchemy recognizes them.
Warning, Error, InterfaceError, DatabaseError = sqlite3.Warning, sqlite3.Error, sqlite3.InterfaceError, sqlite3.DatabaseError
DataError, OperationalError, IntegrityError = sqlite3.DataError, sqlite3.OperationalError, sqlite3.IntegrityError
InternalError, ProgrammingError, NotSupportedError = sqlite3.InternalError, sqlite3.ProgrammingError, sqlite3.NotSupportedError

MAX_PARAMS = 100  # per statement
TIMEOUT = 60
transport: httpx.BaseTransport | None = None  # tests put a stand-in for D1 here

_READS = re.compile(r"\s*(SELECT|WITH|PRAGMA|EXPLAIN)\b", re.I)
_RETURNING = re.compile(r"\bRETURNING\b", re.I)
_MARKS = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|\?")  # skips over quoted text


def fit_params(sql: str, params: list) -> tuple[str, list]:
    """D1 takes at most 100 values per statement; more travel as one JSON list."""
    if len(params) <= MAX_PARAMS:
        return sql, params
    n = count()
    return _MARKS.sub(lambda m: f"json_extract(?1, '$[{next(n)}]')" if m[0] == "?" else m[0], sql), [json.dumps(params)]


class Cursor:
    arraysize = 1

    def __init__(self, connection: "Connection"):
        self.connection = connection
        self.description, self.rowcount, self.lastrowid = None, -1, None
        self._rows = iter(())

    def execute(self, sql: str, params=()):
        sql, params = fit_params(sql, list(params))
        self.description, self._rows = None, iter(())
        if sql.startswith("PRAGMA temp."):
            return self  # SQLAlchemy looks for temporary tables too; D1 has none and refuses the question
        if _READS.match(sql) or _RETURNING.search(sql):
            self.connection.send_pending()
            columns, *rows = self.connection.post("read", [{"sql": sql, "params": params}]) or [[]]
            self.description = [(c, None, None, None, None, None, None) for c in columns]
            self._rows = map(tuple, rows)
        else:
            self.connection.pending.append({"sql": sql, "params": params})
        return self

    def executemany(self, sql: str, many):
        for params in many:
            self.execute(sql, params)
        return self

    def fetchone(self):
        return next(self._rows, None)

    def fetchmany(self, size: int | None = None):
        return [row for _, row in zip(range(size or self.arraysize), self._rows)]

    def fetchall(self):
        return list(self._rows)

    def close(self) -> None:
        self._rows = iter(())


class Connection:
    def __init__(self, url: str):
        self._http = _client(url)
        self.pending: list[dict] = []

    def post(self, kind: str, statements: list[dict]):
        try:
            r = self._http.post("/" + kind, content=json.dumps(statements), headers={"Content-Type": "application/json"})
        except httpx.HTTPError as exc:
            raise OperationalError(f"D1 can't be reached: {exc}") from exc
        if r.is_error:
            raise (IntegrityError if "constraint failed" in r.text else OperationalError)(r.text[:1000])
        return r.json()

    def send_pending(self) -> None:
        if self.pending:
            statements, self.pending = self.pending, []
            self.post("batch", statements)

    def cursor(self) -> Cursor:
        return Cursor(self)

    commit = send_pending

    def rollback(self) -> None:
        self.pending = []

    close = rollback


_clients: dict[str, httpx.Client] = {}


def _client(url: str) -> httpx.Client:
    if transport is not None:
        return httpx.Client(base_url=url, transport=transport)
    if url not in _clients:
        _clients[url] = httpx.Client(base_url=url, timeout=TIMEOUT, trust_env=False)
    return _clients[url]


def connect(url: str) -> Connection:
    return Connection(url)


class _Float(types.Float):
    """JavaScript has one kind of number, so 5.0 comes back from D1 as 5."""

    def result_processor(self, dialect, coltype):
        return lambda value: None if value is None else float(value)


class D1Dialect(SQLiteDialect):
    driver = "d1"
    supports_statement_cache = True
    supports_sane_rowcount = supports_sane_multi_rowcount = False  # not known until commit
    # Asking for a row back would make the write a read, sent on its own instead of with the batch.
    insert_returning = update_returning = delete_returning = False
    insert_executemany_returning = use_insertmanyvalues = False
    colspecs = {**SQLiteDialect.colspecs, types.Float: _Float}

    @classmethod
    def import_dbapi(cls):
        import app.d1

        return app.d1

    @classmethod
    def get_pool_class(cls, url):
        return NullPool  # a connection is only a list of held writes

    def create_connect_args(self, url):
        return [f"http://{url.host}"], {}

    def _get_server_version_info(self, connection):
        return sqlite_version_info

    def get_isolation_level(self, dbapi_connection):
        return "SERIALIZABLE"


registry.register("sqlite.d1", "app.d1", "D1Dialect")
