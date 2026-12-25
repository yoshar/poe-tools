"""Pull poe.ninja prices for every league into the database."""
import logging
from datetime import timedelta

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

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
        if previous is not None:
            previous.is_current = False
        newest.is_current = True
        session.flush()
        roll_patch_for_league(session, newest.name, had_previous=previous is not None)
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


def store_category(session: Session, league: League, category: str, result) -> int:
    now = utcnow()
    existing = {
        p.item_key: p
        for p in session.scalars(
            select(ItemPrice).where(ItemPrice.league_id == league.id, ItemPrice.category == category)
        )
    }
    last = _last_history_time(session, league.id, category)
    if last is not None and last.tzinfo is None:  # SQLite drops tz info
        last = last.replace(tzinfo=now.tzinfo)
    write_history = category not in NO_HISTORY and (last is None or now - last >= HISTORY_MIN_GAP)

    seen = set()
    for ln in result.lines:
        if ln.item_key in seen:
            continue
        seen.add(ln.item_key)
        row = existing.get(ln.item_key)
        if row is None:
            row = ItemPrice(league_id=league.id, category=category, item_key=ln.item_key)
            session.add(row)
        row.name = ln.name
        row.base_type = ln.base_type
        row.variant = ln.variant
        row.corrupted = ln.corrupted
        row.links = ln.links
        row.chaos_value = ln.chaos_value
        row.divine_value = ln.divine_value
        row.listing_count = ln.listing_count
        row.volume_chaos = ln.volume_chaos
        row.icon = ln.icon
        row.details = ln.details
        row.item_class = ln.item_class
        row.gem_level = ln.gem_level
        row.gem_quality = ln.gem_quality
        row.sample_count = ln.sample_count
        row.days_priced = ln.days_priced
        row.updated_at = now
        if write_history:
            session.add(
                PriceHistory(
                    league_id=league.id,
                    category=category,
                    item_key=ln.item_key,
                    recorded_at=now,
                    chaos_value=ln.chaos_value,
                    listing_count=ln.listing_count,
                    volume_chaos=ln.volume_chaos,
                )
            )
    # Items poe.ninja no longer lists are removed from "current" prices (history keeps them).
    for key, row in existing.items():
        if key not in seen:
            session.delete(row)
    # The Currency exchange is the source of the divine rate; other categories only fill it in if missing.
    if result.chaos_per_divine and (category == "Currency" or league.chaos_per_divine is None):
        league.chaos_per_divine = result.chaos_per_divine
        league.rate_updated_at = now
    return len(seen)


def prune_history(session: Session) -> None:
    """Keep every point for history_full_days, then only the first point of each day."""
    cutoff = utcnow() - timedelta(days=settings.history_full_days)
    session.execute(
        text(
            """
            DELETE FROM price_history WHERE id IN (
              SELECT id FROM (
                SELECT id, ROW_NUMBER() OVER (
                  PARTITION BY league_id, category, item_key, date(recorded_at)
                  ORDER BY recorded_at) AS rn
                FROM price_history WHERE recorded_at < :cutoff
              ) t WHERE rn > 1
            )
            """
        ),
        {"cutoff": cutoff},
    )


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
        prune_history(session)
        session.commit()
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
    last = session.scalar(
        select(ItemPrice.updated_at)
        .where(ItemPrice.league_id == league.id, ItemPrice.category == "Currency")
        .order_by(ItemPrice.updated_at.desc())
        .limit(1)
    )
    now = utcnow()
    if last is not None and last.tzinfo is None:
        last = last.replace(tzinfo=now.tzinfo)
    if last is not None and now - last < CURRENCY_MIN_AGE:
        return league
    try:
        result = client.category(league.id, "Currency", KIND["Currency"])
    except NotModified:
        return league
    store_category(session, league, "Currency", result)
    session.commit()
    return league
