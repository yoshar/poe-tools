"""The database: a SQLite file on your own computer, Cloudflare D1 when hosted. Both speak the same SQL."""
import threading
from collections.abc import Iterator
from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, TypeDecorator, create_engine, event, func, inspect, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from . import d1  # noqa: F401  (registers sqlite+d1://)
from .config import settings


class Base(DeclarativeBase):
    pass


class UtcDateTime(TypeDecorator):
    """SQLite has no time zones: store UTC, and say so again when reading."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect):
        return None if value is None else value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect):
        return None if value is None else value.replace(tzinfo=timezone.utc)


def make_engine(url: str):
    engine = create_engine(url)
    if make_url(url).drivername != "sqlite+d1":  # D1 checks foreign keys by itself

        @event.listens_for(engine, "connect")
        def _setup(connection, _record):
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA journal_mode = WAL")  # pages can be read during a refresh
            connection.execute("PRAGMA busy_timeout = 30000")

    return engine


engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

_last_ids: dict[str, int] = {}
_id_lock = threading.Lock()


@event.listens_for(Session, "before_flush")
def _give_ids(session: Session, _context, _instances) -> None:
    """Number new rows here instead of in the database, so that D1 can save a whole change at once (see app/d1.py).

    Safe because only one copy of the app writes.
    """
    with _id_lock:
        if not _last_ids:  # before anything of this change is held back, so that this read doesn't split it
            with session.no_autoflush:
                for table in Base.metadata.sorted_tables:
                    keys = list(table.primary_key.columns)
                    if len(keys) == 1 and isinstance(keys[0].type, Integer):
                        _last_ids[table.name] = session.scalar(select(func.max(keys[0]))) or 0
        for obj in session.new:
            table = inspect(obj).mapper.local_table.name
            if table in _last_ids and obj.id is None:
                _last_ids[table] += 1
                obj.id = _last_ids[table]


def forget_ids() -> None:
    """After the tables were replaced from outside."""
    _last_ids.clear()


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
