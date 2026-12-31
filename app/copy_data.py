"""Move the data between databases by hand. docs/hosting.md and the README say when.

    python -m app.copy_data from-postgres [URL]   old Postgres database -> the current one, replacing what is in it
    python -m app.copy_data to-d1 FILE.sql        the current one -> a file for `wrangler d1 execute --remote --file`
"""
import subprocess
import sys

from sqlalchemy import create_engine, func, insert, inspect, select, text
from sqlalchemy.dialects.sqlite.base import SQLiteDialect

from . import models  # noqa: F401  (fills Base.metadata)
from .db import Base, engine

OLD_URL = "postgresql+psycopg://postgres:postgres@db:5432/poetools"  # the `db` service in docker-compose.yml
SKIP = {"saved_results"}  # worked out again when needed
ROWS_AT_ONCE = 5000
MAX_STATEMENT = 90_000  # bytes; D1 stops at 100 KB
MAX_LITERAL = 40_000  # bytes, for one value


def from_postgres(url: str) -> None:
    subprocess.run(["alembic", "upgrade", "head"], check=True)
    source = create_engine(url)
    with source.connect() as old, engine.begin() as new:
        for table in reversed(Base.metadata.sorted_tables):
            new.execute(table.delete())
        for table in Base.metadata.sorted_tables:
            if table.name in SKIP or not inspect(old).has_table(table.name):
                continue
            has = {c["name"] for c in inspect(old).get_columns(table.name)}
            columns = [c for c in table.columns if c.name in has]  # the rest get their defaults
            rows = old.execution_options(yield_per=ROWS_AT_ONCE).execute(select(*columns)).mappings()
            for part in rows.partitions():
                new.execute(insert(table), [dict(r) for r in part])
            before = old.scalar(select(func.count()).select_from(table))
            after = new.scalar(select(func.count()).select_from(table))
            if before != after:
                raise SystemExit(f"{table.name}: copied {after} of {before} rows; nothing was changed")
            print(f"{table.name}: {after} rows")


def _literal(value) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    return repr(value)


def _pieces(value: str) -> list[str]:
    size = MAX_LITERAL // 4  # a character is at most 4 bytes
    return [value[i:i + size] for i in range(0, len(value), size)]


def sql_dump(connection):
    """Statements that rebuild the tables and rows in an empty database, each within D1's size limit."""
    quote = SQLiteDialect().identifier_preparer.quote
    schema = connection.execute(text("SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'")).all()
    create = {name: sql for kind, name, sql in schema if kind == "table"}
    order = ["alembic_version", *(t.name for t in Base.metadata.sorted_tables)]
    for name in order:
        yield create[name] + ";"
    for name in order:
        if name in SKIP:
            continue
        rows = connection.execute(text(f"SELECT rowid, * FROM {quote(name)}"))
        columns = list(rows.keys())[1:]
        start = f"INSERT INTO {quote(name)} ({', '.join(map(quote, columns))}) VALUES\n"
        batch, size = [], len(start)
        for rowid, *values in rows:
            long = {}
            for i, v in enumerate(values):
                if isinstance(v, str) and len(v.encode()) > MAX_LITERAL // 4:
                    first, *long[i] = _pieces(v)
                    values[i] = first
            line = "(" + ", ".join(map(_literal, values)) + ")"
            line_size = len(line.encode()) + 2
            if batch and size + line_size > MAX_STATEMENT:
                yield start + ",\n".join(batch) + ";"
                batch, size = [], len(start)
            batch.append(line)
            size += line_size
            if any(long.values()):  # add the rest of the long values piece by piece
                yield start + ",\n".join(batch) + ";"
                batch, size = [], len(start)
                key = Base.metadata.tables[name].primary_key.columns
                where = " AND ".join(f"{quote(c.name)} = {_literal(values[columns.index(c.name)])}" for c in key)
                for i, pieces in long.items():
                    for piece in pieces:
                        yield f"UPDATE {quote(name)} SET {quote(columns[i])} = {quote(columns[i])} || {_literal(piece)} WHERE {where};"
        if batch:
            yield start + ",\n".join(batch) + ";"
    for kind, _name, sql in schema:
        if kind == "index":
            yield sql + ";"


def to_d1(path: str) -> None:
    with engine.connect() as connection, open(path, "w", encoding="utf-8", newline="\n") as f:
        connection.exec_driver_sql("BEGIN")  # one moment in time, even while the app is running
        for statement in sql_dump(connection):
            f.write(statement + "\n")
    print(f"Wrote {path}")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["from-postgres", *url] if len(url) < 2:
            from_postgres(url[0] if url else OLD_URL)
        case ["to-d1", path]:
            to_d1(path)
        case _:
            raise SystemExit(__doc__)
