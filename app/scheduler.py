import logging
import threading
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.background import BackgroundScheduler

from .config import settings
from .db import SessionLocal
from .ingest import run_fetch
from .ninja import NinjaClient
from .scry_sources import sync_sources
from .wiki import WikiClient
from .wiki_sync import SOURCE as WIKI, is_due, run_sync

log = logging.getLogger(__name__)
_client: NinjaClient | None = None
running = threading.Lock()  # held by the host's scheduler and the buttons on /refreshes, so they don't overlap


def fetch_job() -> None:
    global _client
    if _client is None:
        _client = NinjaClient()
    with SessionLocal() as session:
        entry = run_fetch(session, _client)
        log.info("poe.ninja fetch ok=%s\n%s", entry.ok, entry.message)


def wiki_job() -> None:
    with SessionLocal() as session:
        if not is_due(session):
            return
        client = WikiClient()
        try:
            entry = run_sync(session, client)
        finally:
            client.close()
        log.info("wiki sync ok=%s\n%s", entry.ok, entry.message)


def sources_job() -> None:
    """Checks every hour, reads each source once a week."""
    with SessionLocal() as session:
        sync_sources(session)


def run_due() -> None:
    """Everything the timers below would do, one after the other, for a host that brings its own scheduler."""
    for job in (fetch_job, wiki_job, sources_job):
        try:
            job()
        except Exception:  # one broken job shouldn't stop the others
            log.exception("%s failed", job.__name__)


def refresh_now(source: str) -> None:
    """Refresh one of REFRESHES (refreshes.py) whether or not it is due."""
    with SessionLocal() as session:
        if source == "poe.ninja":
            client = NinjaClient()  # a new one, so that prices are read even if poe.ninja says nothing changed
            try:
                run_fetch(session, client)
            finally:
                client.close()
        elif source == WIKI:
            client = WikiClient()
            try:
                run_sync(session, client)
            finally:
                client.close()
        else:
            sync_sources(session, force=True, only=source)


def start_scheduler() -> BackgroundScheduler:
    sched = BackgroundScheduler(timezone="UTC")
    sched.add_job(
        fetch_job,
        "interval",
        minutes=settings.fetch_interval_minutes,
        next_run_time=datetime.now(timezone.utc),  # also run once at startup
        max_instances=1,
        coalesce=True,
        id="ninja_fetch",
    )
    sched.add_job(
        wiki_job,
        "interval",
        hours=6,  # only checks whether a sync is due, so restarts and failures don't push it back a week
        next_run_time=datetime.now(timezone.utc) + timedelta(minutes=1),  # after the first fetch has set the league
        max_instances=1,
        coalesce=True,
        id="wiki_sync",
    )
    sched.add_job(
        sources_job,
        "interval",
        hours=1,
        next_run_time=datetime.now(timezone.utc) + timedelta(minutes=1),
        max_instances=1,
        coalesce=True,
        id="source_sync",
    )
    sched.start()
    return sched
