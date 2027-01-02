"""Saving to Cloudflare D1 (app/d1.py) and moving data there (app/copy_data.py)."""
import sqlite3
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import sessionmaker

from app import copy_data, d1, db, ingest
from app.db import Base, make_engine
from app.ingest import run_fetch, store_category
from app.models import DropLeague, ItemPrice, League, Patch, PriceHistory, utcnow
from app.ninja import CategoryResult, PriceLine
from app.seed import seed_if_empty
from tests.fake_d1 import FakeD1


@pytest.fixture
def server(monkeypatch):
    fake = FakeD1()
    monkeypatch.setattr(d1, "transport", httpx.MockTransport(fake.handle))
    return fake


@pytest.fixture
def d1_session(server):
    engine = make_engine("sqlite+d1://d1.internal")
    Base.metadata.create_all(engine)
    db.forget_ids()
    with sessionmaker(bind=engine, expire_on_commit=False)() as s:
        yield s
    db.forget_ids()


def test_a_change_is_saved_whole_or_not_at_all(d1_session, server):
    d1_session.add(Patch(name="One"))
    d1_session.commit()
    server.requests.clear()
    d1_session.add_all([League(id="L", name="L"), Patch(name="Two"), Patch(name="One")])  # patch names are unique
    with pytest.raises(IntegrityError):
        d1_session.commit()
    d1_session.rollback()
    assert server.requests.count("/batch") == 1
    assert d1_session.scalars(select(Patch.name)).all() == ["One"] and d1_session.get(League, "L") is None


def test_the_migrations_build_an_empty_d1(server, monkeypatch):
    monkeypatch.setattr(db, "engine", make_engine("sqlite+d1://d1.internal"))
    command.upgrade(Config("alembic.ini"), "head")
    command.upgrade(Config("alembic.ini"), "head")  # as on every later start
    tables = {name for (name,) in server.db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert tables >= {"alembic_version", *Base.metadata.tables}


def test_a_rollback_sends_nothing(d1_session, server):
    server.requests.clear()
    d1_session.add(League(id="L", name="L"))
    d1_session.flush()
    d1_session.rollback()
    assert "/batch" not in server.requests


def test_values_come_back_as_they_went_in(d1_session):
    at = datetime(2026, 12, 31, 5, 6, 7, 89, tzinfo=timezone(timedelta(hours=-5)))
    d1_session.add(League(id="L", name="It's 5 o'clock?", chaos_per_divine=200.0, rate_updated_at=at, active=False))
    d1_session.commit()
    d1_session.expire_all()
    league = d1_session.get(League, "L")
    assert (league.name, league.active, league.rate_updated_at) == ("It's 5 o'clock?", False, at)
    assert isinstance(league.chaos_per_divine, float)


def test_more_values_than_d1_allows(d1_session):
    d1_session.add_all(League(id=f"L{i}", name="?") for i in range(250))
    d1_session.commit()
    wanted = [f"L{i}" for i in range(0, 250, 2)]
    assert len(d1_session.scalars(select(League.id).where(League.id.in_(wanted), League.name != "'?'")).all()) == 125


def test_an_unreachable_database_is_an_ordinary_error(d1_session, monkeypatch):
    def fail(_request):
        raise httpx.ConnectError("no")

    monkeypatch.setattr(d1, "transport", httpx.MockTransport(fail))
    with pytest.raises(OperationalError):
        d1_session.scalar(select(func.count()).select_from(League))


# --- saving prices


def line(key, **kw):
    values = {"item_key": key, "name": key, "base_type": None, "variant": None, "corrupted": False, "links": None, "chaos_value": 1.5,
              "divine_value": None, "listing_count": 20, "volume_chaos": None}
    return PriceLine(**values | kw)


def test_only_changed_prices_are_written(session, monkeypatch):
    league = League(id="L", name="L", chaos_per_divine=200.0)
    session.add(league)
    session.commit()
    written = []
    monkeypatch.setattr(ingest, "_parts", lambda rows, real=ingest._parts: written.append([r[0] for r in rows]) or real(rows))

    def store(*lines):
        written.clear()
        n = store_category(session, league, "UniqueJewel", CategoryResult(list(lines)))
        session.commit()
        return n, written[0], dict(session.execute(select(ItemPrice.item_key, ItemPrice.name)).all())

    tip = {"explicit": ["a 'quoted' line"]}
    assert store(line("a", details=tip), line("b"), line("c"))[:2] == (3, ["a", "b", "c"])
    assert store(line("a", details=tip), line("b", chaos_value=2.0), line("c", name="Renamed")) == (
        3, ["b", "c"], {"a": "a", "b": "b", "c": "Renamed"})
    assert store(line("a", details=tip))[1:] == ([], {"a": "a"})
    assert session.scalar(select(ItemPrice.details)) == tip
    assert session.scalar(select(func.count()).select_from(PriceHistory)) == 3  # the later ones came too soon


def test_history_is_thinned_to_the_first_point_of_each_day(session, monkeypatch):
    monkeypatch.setattr(ingest, "PRUNE_AT_ONCE", 2)
    session.add(League(id="L", name="L"))
    old = (utcnow() - timedelta(days=30)).replace(hour=0, minute=0, second=0, microsecond=0)
    times = [old, old + timedelta(hours=1), old + timedelta(hours=23), old + timedelta(hours=24), old + timedelta(hours=30),
             old + timedelta(hours=47), utcnow() - timedelta(hours=2), utcnow() - timedelta(hours=1)]
    for key in ("a", "b"):
        session.add_all(PriceHistory(league_id="L", category="C", item_key=key, recorded_at=t, chaos_value=1.0) for t in times)
    session.commit()
    ingest.prune_history(session)
    left = session.scalars(select(PriceHistory.recorded_at).where(PriceHistory.item_key == "a").order_by(PriceHistory.id)).all()
    assert left == [times[0], times[3], times[6], times[7]]
    assert session.scalar(select(func.count()).select_from(PriceHistory)) == 8


# --- moving the data


def test_the_file_for_d1_rebuilds_everything(session, ninja_client):
    seed_if_empty(session)
    run_fetch(session, ninja_client)
    session.add(DropLeague(id="x", name="It's; long", observed_total=1, generated_at="", counts={f"Cärd '{i}'": i for i in range(9000)}))
    session.execute(text("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)"))
    session.commit()
    statements = list(copy_data.sql_dump(session.connection()))
    assert max(len(s.encode()) for s in statements) < 100_000
    copy = sqlite3.connect(":memory:")
    copy.execute("PRAGMA foreign_keys = ON")
    copy.executescript("\n".join(statements))
    for table in Base.metadata.sorted_tables:
        if table.name not in copy_data.SKIP:
            query = f"SELECT * FROM {table.name} ORDER BY 1, 2, 3"
            ours = [tuple(float(v) if isinstance(v, int) else v for v in r) for r in session.execute(text(query))]
            assert [tuple(float(v) if isinstance(v, int) else v for v in r) for r in copy.execute(query)] == ours, table.name
