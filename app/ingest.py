"""Pull poe.ninja prices for every league into the database."""
import json
import logging
from collections.abc import Iterator
from datetime import timedelta

from sqlalchemy import TextClause, delete, func, select, text
from sqlalchemy.orm import Session, aliased

from .config import settings
from .models import FetchLog, ItemPrice, League, Patch, PriceHistory, utcnow
from .patches import copy_patch, current_patch, set_current
from .ninja import CATEGORIES, KIND, NinjaClient, NotModified

log = logging.getLogger(__name__)

# Thousands of gem lines an hour would swamp the history table, and no tool reads their history.
NO_HISTORY = {"SkillGem"}
HISTORY_MIN_GAP = timedelta(minutes=55)  # at most one history point per item per hour


def sync_leagues(session: Session, client: NinjaClient) -> League | None:
    """Record poe.ninja's league list and return the current challenge league (listed first).

    When the first league changes (a new league launched), the new one becomes current and the game data
    rolls over to a patch for it: see `roll_patch_for_league`.
    """
    listed = client.leagues()
    seen = set()
    for i, lg in enumerate(listed):
        seen.add(lg["id"])
        row = session.get(League, lg["id"])
        if row is None:
            row = League(id=lg["id"], name=lg.get("name") or lg["id"])
            session.add(row)
        row.name = lg.get("name") or lg["id"]
        row.sort_order = i
        row.active = True
    for row in session.scalars(select(League)):
        if row.id not in seen:
            row.active = False
    if not listed:
        return current_league(session)
    newest = session.get(League, listed[0]["id"])
    previous = current_league(session)
    if previous is None or previous.id != newest.id:
        # The patch first: if this stops halfway, the league still counts as new and the next run does both.
        roll_patch_for_league(session, newest.name, had_previous=previous is not None)
        if previous is not None:
            previous.is_current = False
        newest.is_current = True
    session.flush()
    return newest


def current_league(session: Session) -> League | None:
    return session.scalar(select(League).where(League.is_current))


def roll_patch_for_league(session: Session, league_name: str, had_previous: bool) -> None:
    """Make sure the game data has a patch for a newly started league.

    If a patch named after the league already exists (made ahead of time from the patch notes), it becomes
    current. Otherwise the current patch is copied under the league's name and flagged for review, so the
    tools keep working on launch day and the admin page shows what needs checking.
    """
    existing = session.scalar(select(Patch).where(Patch.name == league_name))
    if existing is not None:
        set_current(session, existing)
        return
    source = current_patch(session)
    if source is None or not had_previous:
        return  # first run on an empty database: the seed patch is already right
    new = copy_patch(session, source, league_name)
    new.needs_review = True
    new.notes = f"Created automatically when {league_name} started. Check it against the patch notes."
    log.info("league changed: created patch %s from %s", league_name, source.name)


def _last_history_time(session: Session, league_id: str, category: str):
    return session.scalar(
        select(PriceHistory.recorded_at)
        .where(PriceHistory.league_id == league_id, PriceHistory.category == category)
        .order_by(PriceHistory.recorded_at.desc())
        .limit(1)
    )


# One statement saves thousands of rows: they travel as a single JSON value, since D1 allows 100 values per statement.
LINE_FIELDS = [
    "name", "base_type", "variant", "corrupted", "links", "chaos_value", "divine_value", "listing_count", "volume_chaos",
    "icon", "details", "item_class", "gem_level", "gem_quality", "sample_count", "days_priced",
]
HISTORY_FIELDS = ["chaos_value", "listing_count", "volume_chaos"]
MAX_JSON = 1_000_000  # characters; D1 takes 2 MB per value


def _insert(table: str, fields: list[str], then: str = "") -> TextClause:
    values = ", ".join(f"json_extract(value, '$[{i}]')" for i in range(len(fields)))
    return text(
        f"INSERT INTO {table} (league_id, category, {', '.join(fields)}) "
        f"SELECT :league, :category, {values} FROM json_each(:rows) WHERE true {then}"
    )


SAVE_PRICES = _insert(
    "item_prices", ["item_key", "updated_at", *LINE_FIELDS],
    "ON CONFLICT (league_id, category, item_key) DO UPDATE SET "
    + ", ".join(f"{f} = excluded.{f}" for f in ["updated_at", *LINE_FIELDS] if f != "name"),
)
SAVE_HISTORY = _insert("price_history", ["item_key", "recorded_at", *HISTORY_FIELDS])


def _parts(rows: list[list]) -> Iterator[str]:
    """The rows as JSON lists, each small enough for one value."""
    part, size = [], 0
    for row in rows:
        encoded = json.dumps(row)
        if part and size + len(encoded) > MAX_JSON:
            yield f"[{','.join(part)}]"
            part, size = [], 0
        part.append(encoded)
        size += len(encoded) + 1
    if part:
        yield f"[{','.join(part)}]"


def store_category(session: Session, league: League, category: str, result) -> int:
    now = utcnow()
    last = _last_history_time(session, league.id, category)
    write_history = category not in NO_HISTORY and (last is None or now - last >= HISTORY_MIN_GAP)

    lines = {}
    for ln in result.lines:
        lines.setdefault(ln.item_key, [getattr(ln, f) for f in LINE_FIELDS])
    mine = (ItemPrice.league_id == league.id, ItemPrice.category == category)
    columns = [getattr(ItemPrice, f) for f in LINE_FIELDS]
    before = {row.item_key: list(row) for row in session.execute(select(ItemPrice.item_key, *columns).where(*mine))}
    before = {key: row[1:] for key, row in before.items()}

    # Items poe.ninja no longer lists are removed from "current" prices (history keeps them). A renamed one starts over,
    # because the update below leaves the name alone.
    gone = [k for k, row in before.items() if k not in lines or row[0] != lines[k][0]]
    if gone:
        listed = select(func.json_each(json.dumps(gone)).table_valued("value").c.value)
        session.execute(delete(ItemPrice).where(*mine, ItemPrice.item_key.in_(listed)).execution_options(synchronize_session=False))
    # Only what changed is written: D1 counts written rows, and most prices are the same as half an hour ago.
    stored = now.strftime("%Y-%m-%d %H:%M:%S.%f")  # as SQLAlchemy stores it
    changed = [[k, stored, *row] for k, row in lines.items() if before.get(k) != row]
    for part in _parts(changed):
        session.execute(SAVE_PRICES, {"league": league.id, "category": category, "rows": part})
    if write_history:
        points = [[k, stored, *(row[LINE_FIELDS.index(f)] for f in HISTORY_FIELDS)] for k, row in lines.items()]
        for part in _parts(points):
            session.execute(SAVE_HISTORY, {"league": league.id, "category": category, "rows": part})
    # The Currency exchange is the source of the divine rate; other categories only fill it in if missing.
    if result.chaos_per_divine and (category == "Currency" or league.chaos_per_divine is None):
        league.chaos_per_divine = result.chaos_per_divine
        league.rate_updated_at = now
    return len(lines)


PRUNE_AT_ONCE = 10_000  # D1 stops statements that change too many rows


def prune_history(session: Session) -> None:
    """Keep every point for history_full_days, then only the first point of each day."""
    cutoff = utcnow() - timedelta(days=settings.history_full_days)
    earlier = aliased(PriceHistory)
    day = func.date(PriceHistory.recorded_at)
    old = select(PriceHistory.id).where(
        PriceHistory.recorded_at < cutoff,
        select(earlier.id).where(
            earlier.league_id == PriceHistory.league_id, earlier.category == PriceHistory.category,
            earlier.item_key == PriceHistory.item_key, earlier.recorded_at >= day, earlier.recorded_at < PriceHistory.recorded_at,
        ).exists(),
    )
    ids = list(session.scalars(old))
    for i in range(0, len(ids), PRUNE_AT_ONCE):
        chunk = select(func.json_each(json.dumps(ids[i:i + PRUNE_AT_ONCE])).table_valued("value").c.value)
        session.execute(delete(PriceHistory).where(PriceHistory.id.in_(chunk)).execution_options(synchronize_session=False))
        session.commit()


def _first_today(session: Session) -> bool:
    """Whether no fetch has finished yet today, for work that is only needed once a day."""
    today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    done = select(FetchLog.id).where(FetchLog.source == "poe.ninja", FetchLog.ok, FetchLog.started_at >= today)
    return session.scalar(done.limit(1)) is None


def run_fetch(session: Session, client: NinjaClient) -> FetchLog:
    entry = FetchLog(started_at=utcnow())
    session.add(entry)
    session.commit()
    notes = []
    ok = True
    try:
        league = sync_leagues(session, client)
        session.commit()
        for league in [league] if league else []:
            changed = False
            for category, kind in CATEGORIES:
                try:
                    result = client.category(league.id, category, kind)
                except NotModified:
                    continue
                except Exception as exc:  # one bad category shouldn't stop the rest
                    ok = False
                    notes.append(f"{league.id}/{category}: {exc}")
                    log.exception("fetch failed for %s/%s", league.id, category)
                    session.rollback()
                    continue
                n = store_category(session, league, category, result)
                changed = True
                notes.append(f"{league.id}/{category}: {n} items")
            if changed:
                league.prices_updated_at = utcnow()
            session.commit()
        if _first_today(session):
            prune_history(session)
    except Exception as exc:
        ok = False
        session.rollback()
        notes.append(f"fatal: {exc}")
        log.exception("fetch run failed")
    entry = session.merge(entry)
    entry.finished_at = utcnow()
    entry.ok = ok
    entry.message = "\n".join(notes)
    session.commit()
    # Keep about three weeks of runs.
    old = select(FetchLog.id).where(FetchLog.source == entry.source).order_by(FetchLog.id.desc()).offset(1000)
    session.execute(delete(FetchLog).where(FetchLog.id.in_(old.scalar_subquery())))
    session.commit()
    return entry


CURRENCY_MIN_AGE = timedelta(minutes=5)  # poe.ninja caches responses for about 5 minutes


def refresh_currency(session: Session, client: NinjaClient) -> League | None:
    """Refresh the current league's Currency prices (and so the divine rate), at most every 5 minutes."""
    league = current_league(session)
    if league is None:
        return None
    last, now = league.rate_updated_at, utcnow()
    if last is not None and now - last < CURRENCY_MIN_AGE:
        return league
    try:
        result = client.category(league.id, "Currency", KIND["Currency"])
    except NotModified:
        return league
    store_category(session, league, "Currency", result)
    session.commit()
    return league
