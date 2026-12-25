"""Keep the current patch's lists in step with the PoE Wiki, without undoing edits made in /admin.

Each patch remembers what the wiki said last time (`Patch.wiki_data`). A sync applies only what the wiki changed since
then, and only to values that still match what the wiki said, so anything changed, added or removed by hand stays.
"""
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import seed, wiki
from .config import settings
from .ingest import current_league
from .models import FetchLog, GarishOutcome, KingsmarchReward, Patch, T0Unique, utcnow
from .patches import current_patch
from .refreshes import CHECK
from .tools.gems import rules_for

log = logging.getLogger(__name__)

SOURCE = "wiki"
MIN_KEPT = 0.7  # a list that suddenly loses more than this leaves is a broken page, not a patch


@dataclass(frozen=True)
class WikiList:
    label: str
    attribute: str  # on Patch
    fetch: Callable[[wiki.WikiClient], dict[str, dict]]
    key: Callable[[object], str]
    make: Callable[[str, dict], object]
    seeded: Callable[[], list]  # what a patch that was never synced started from


def _kingsmarch_row(key: str, fields: dict) -> KingsmarchReward:
    port, name = key.split("|", 1)
    return KingsmarchReward(port=port, name=name, **fields)


LISTS = [
    WikiList(
        "Garish Power jewels", "garish_outcomes", wiki.garish_outcomes, lambda r: r.name,
        lambda key, fields: GarishOutcome(name=key, **fields), seed.garish_rows,
    ),
    WikiList(
        "T0 uniques", "t0_uniques", wiki.t0_uniques, lambda r: r.name,
        lambda key, fields: T0Unique(name=key, note="", **fields), seed.t0_rows,
    ),
    WikiList(
        "Kingsmarch pools", "kingsmarch_rewards", wiki.kingsmarch_rewards, lambda r: f"{r.port}|{r.name}",
        _kingsmarch_row, seed.kingsmarch_rows,
    ),
]


def merge(rows: list, before: dict[str, dict], now: dict[str, dict], key: Callable, make: Callable) -> list[str]:
    """Apply what changed on the wiki to `rows` in place, and say what was done."""
    done = []
    mine = {key(r): r for r in rows}
    for k, fields in now.items():
        row = mine.get(k)
        if row is None:
            if k not in before:  # otherwise it was removed by hand
                rows.append(make(k, fields))
                done.append(f"added {k}")
            continue
        for field, value in fields.items():
            old = before.get(k, {}).get(field)
            if old != value and getattr(row, field) == old:
                setattr(row, field, value)
                done.append(f"{k}: {field} is now {value!r}")
    for k, fields in before.items():
        row = mine.get(k)
        if k not in now and row is not None and all(getattr(row, f) == v for f, v in fields.items()):
            rows.remove(row)
            done.append(f"removed {k}")
    return done


def _sync_list(patch: Patch, spec: WikiList, client: wiki.WikiClient) -> list[str]:
    now = spec.fetch(client)
    before = (patch.wiki_data or {}).get(spec.attribute)
    if before is None:
        fields = list(next(iter(now.values()), {}))
        before = {spec.key(r): {f: getattr(r, f) for f in fields} for r in spec.seeded()}
    if len(now) < MIN_KEPT * len(before):
        raise wiki.WikiError(f"only {len(now)} entries, down from {len(before)}, so nothing was changed")
    done = merge(getattr(patch, spec.attribute), before, now, spec.key, spec.make)
    patch.wiki_data = {**(patch.wiki_data or {}), spec.attribute: now}  # a new dict, so the change is saved
    return done


def _missing_weights(patch: Patch) -> list[str]:
    return sorted({f"{r.name} has no drop weight on the wiki, so it's left out. Set one by hand"
                   for r in patch.kingsmarch_rewards if r.note == wiki.NO_WEIGHT_NOTE and not r.weight})


def run_sync(session: Session, client: wiki.WikiClient) -> FetchLog:
    started = utcnow()
    notes, ok = [], True

    def attempt(label: str, work: Callable[[], list[str]], nothing: str, prefix: str = "") -> None:
        nonlocal ok
        try:
            found = work()
            session.commit()
            notes.extend([f"{prefix}{label}: {f}" for f in found] or [f"{label}: {nothing}"])
        except Exception as exc:  # one changed page shouldn't stop the rest
            ok = False
            session.rollback()
            notes.append(f"{label} FAILED: {exc}")
            log.exception("wiki sync failed for %s", label)

    patch = current_patch(session)
    if patch is None:
        ok = False
        notes.append("There is no current patch to update")
    else:
        for spec in LISTS:
            attempt(spec.label, lambda: _sync_list(patch, spec, client), "no changes")
        attempt("Kingsmarch numbers", lambda: wiki.check_kingsmarch(client), "match the wiki", CHECK)
        attempt("Gem corruption odds", lambda: wiki.check_gem_odds(client, rules_for(patch)), "match the wiki", CHECK)
        attempt("Kingsmarch weights", lambda: _missing_weights(patch), "none missing", CHECK)
    entry = FetchLog(source=SOURCE, started_at=started, finished_at=utcnow(), ok=ok, message="\n".join(notes))
    session.add(entry)
    session.commit()
    return entry


def is_due(session: Session) -> bool:
    """After a week, or when a new league has started. A failed sync doesn't count, so the next check tries again."""
    last = session.scalar(
        select(FetchLog.started_at)
        .where(FetchLog.source == SOURCE, FetchLog.ok)
        .order_by(FetchLog.started_at.desc())
        .limit(1)
    )
    if last is None or utcnow() - last >= timedelta(days=settings.wiki_interval_days):
        return True
    league = current_league(session)
    return league is not None and league.first_seen_at > last
