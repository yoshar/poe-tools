"""Did each refresh happen? What /refreshes shows, and the warning in the header when something needs a look.

Every automatic refresh writes one `FetchLog` entry per run, with its own `source`. To show a new one here, log its runs
the same way and add it to REFRESHES.
"""
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .ingest import current_league
from .models import FetchLog, League, utcnow
from .patches import current_patch
from .tools.gems import GEM_BUILT_FILE

STARTED = utcnow()  # when this process started; a refresh that never ran isn't late yet right after that
STARTUP_GRACE = timedelta(minutes=15)
STUCK_AFTER = timedelta(minutes=10)  # a run that hasn't finished by then was cut off, e.g. by a restart
WINDOW = timedelta(days=7)
CHECK = "CHECK: "  # a line in a run's message that starts with this needs a person


@dataclass(frozen=True)
class Refresh:
    source: str  # FetchLog.source
    name: str
    feeds: str
    every: timedelta
    late_after: timedelta  # since the last success


REFRESHES = [
    Refresh(
        "poe.ninja", "poe.ninja", "Every price, the divine rate and the current league",
        timedelta(minutes=settings.fetch_interval_minutes), timedelta(minutes=2 * settings.fetch_interval_minutes + 10),
    ),
    Refresh(
        "wiki", "PoE Wiki", "Garish Power jewels, T0 uniques, Kingsmarch pools; compares shipment values and gem odds",
        timedelta(days=settings.wiki_interval_days), timedelta(days=settings.wiki_interval_days, hours=12),
    ),
    Refresh(
        "poedb", "poedb", "Which divination cards drop in each map, card stack sizes and rewards",
        timedelta(days=7), timedelta(days=7, hours=12),
    ),
    Refresh(
        "wraeclast.cards", "wraeclast.cards", "Divination card drop weights", timedelta(days=7), timedelta(days=7, hours=12),
    ),
]


@dataclass
class Problem:
    at: datetime
    until: datetime | None  # set for a gap: nothing ran between the two
    message: str


@dataclass
class Status:
    name: str
    feeds: str
    state: str  # ok, running, waiting, failed, late, check
    every: timedelta | None = None  # None: only happens when someone runs it
    last_ok: datetime | None = None
    last_try: datetime | None = None
    next_due: datetime | None = None
    message: str = ""
    ok_count: int = 0  # both over WINDOW
    failed_count: int = 0
    problems: list[Problem] = field(default_factory=list)
    runs: list[FetchLog] = field(default_factory=list)
    source: str | None = None  # for its refresh button; None: has none

    @property
    def needs_a_look(self) -> bool:
        return self.state in ("failed", "late", "check")


def checks_in(message: str) -> list[str]:
    return [line.removeprefix(CHECK) for line in message.splitlines() if line.startswith(CHECK)]


def _failure(run: FetchLog) -> str:
    return "Stopped before it finished, probably because the site was restarted" if run.finished_at is None else run.message


def _status(session: Session, r: Refresh, now: datetime) -> Status:
    of_source = select(FetchLog).where(FetchLog.source == r.source).order_by(FetchLog.started_at.desc())
    last = session.scalar(of_source.limit(1))
    good = session.scalar(of_source.where(FetchLog.ok).limit(1))
    runs = list(session.scalars(of_source.where(FetchLog.started_at >= now - WINDOW)))
    running = last is not None and last.finished_at is None and now - last.started_at < STUCK_AFTER
    out = Status(
        r.name, r.feeds, "ok", r.every,
        last_ok=good.started_at if good else None,
        last_try=last.started_at if last else None,
        next_due=good.started_at + r.every if good else None,
        message=(_failure(last) if not last.ok and not running else last.message) if last else "",
        runs=runs[:10],
        source=r.source,
    )

    finished = [x for x in runs if not (running and x is last)]
    out.ok_count = sum(x.ok for x in finished)
    out.failed_count = len(finished) - out.ok_count
    out.problems = [Problem(x.started_at, None, _failure(x)) for x in finished if not x.ok]
    for newer, older in zip(runs, runs[1:]):
        if newer.started_at - older.started_at > r.late_after:
            out.problems.append(Problem(older.started_at, newer.started_at, "Nothing ran. The site was off or stuck"))
    out.problems.sort(key=lambda p: p.at, reverse=True)

    if running:
        out.state = "running"
    elif good is None and last is None:
        out.state = "late" if now - STARTED > STARTUP_GRACE else "waiting"
    elif good is None or now - good.started_at > r.late_after:
        out.state = "failed" if not last.ok else "late"
    elif not last.ok:
        out.state = "failed"
    elif checks_in(last.message):
        out.state = "check"
    return out


def _gem_file(session: Session) -> Status:
    """The gem file is rebuilt by hand, so all that can be said is whether it's older than the league."""
    built = datetime.fromisoformat(json.loads(GEM_BUILT_FILE.read_text())["built"])
    league = current_league(session)
    old = league is not None and built < league.first_seen_at
    if old:  # on a new database every league is new, which says nothing about when this one started
        earlier = select(League.id).where(League.first_seen_at < league.first_seen_at - timedelta(hours=1)).limit(1)
        old = session.scalar(earlier) is not None
    return Status(
        "Gem data file", "Gem experience, max levels, tooltips and vendor gems", "check" if old else "ok",
        last_ok=built,
        message=f"Built before {league.name} started. Rebuild it as the league start checklist says" if old else "",
    )


def statuses(session: Session) -> list[Status]:
    now = utcnow()
    return [_status(session, r, now) for r in REFRESHES] + [_gem_file(session)]


def header_warning(session: Session) -> str | None:
    """What the header says, on every page, when something needs a look."""
    names = [s.name for s in statuses(session) if s.needs_a_look]
    patch = current_patch(session)
    if patch is not None and patch.needs_review:
        names.append(f"{patch.name} game data")
    return f"Check {', '.join(names)}" if names else None
