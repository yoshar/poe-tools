"""/refreshes: whether each refresh happened, and the warning in the header when one didn't."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app import refreshes, scheduler, scry_sources, wiki_sync
from app.models import FetchLog, KingsmarchReward, League, Patch, utcnow
from app.refreshes import REFRESHES, header_warning, statuses
from app.saved import forget
from app.wiki import NO_WEIGHT_NOTE
from tests.test_wiki import fake_wiki

NOW = utcnow()


def log(session, source, ago, ok=True, finished=True, message="fine"):
    at = NOW - timedelta(minutes=ago)
    session.add(FetchLog(source=source, started_at=at, finished_at=at if finished else None, ok=ok, message=message))
    session.commit()


def state(session, name="poe.ninja"):
    return next(s for s in statuses(session) if s.name == name)


@pytest.mark.parametrize("runs,expected", [
    ([(5, True, True)], "ok"),
    ([(35, True, True), (1, False, False)], "running"),
    ([(35, True, True), (5, False, True)], "failed"),
    ([(35, True, True), (20, False, False)], "failed"),  # cut off
    ([(120, True, True)], "late"),
    ([(120, True, True), (5, False, True)], "failed"),
    ([(5, False, True)], "failed"),
])
def test_state_of_a_refresh(session, runs, expected):
    for ago, ok, finished in runs:
        log(session, "poe.ninja", ago, ok, finished)
    assert state(session).state == expected


def test_never_run_is_only_late_once_the_site_has_been_up_a_while(session, monkeypatch):
    monkeypatch.setattr(refreshes, "STARTED", utcnow())
    assert state(session).state == "waiting"
    monkeypatch.setattr(refreshes, "STARTED", utcnow() - timedelta(hours=1))
    assert state(session).state == "late"


def test_gaps_and_failures_are_listed(session):
    for ago in (600, 570, 60, 30):
        log(session, "poe.ninja", ago)
    log(session, "poe.ninja", 15, ok=False, message="Covens/Currency: 500")
    log(session, "wiki", 15)
    s = state(session)
    assert (s.ok_count, s.failed_count) == (4, 1)
    failed, gap = s.problems
    assert failed.message == "Covens/Currency: 500" and failed.until is None
    assert gap.until - gap.at == timedelta(minutes=510) and "Nothing ran" in gap.message
    assert state(session, "PoE Wiki").problems == []


def test_a_wiki_difference_needs_a_look(session):
    log(session, "wiki", 5, message="T0 uniques: no changes\nCHECK: Kingsmarch numbers: Wheat value: 13, not 12")
    s = state(session, "PoE Wiki")
    assert s.state == "check"
    assert refreshes.checks_in(s.message) == ["Kingsmarch numbers: Wheat value: 13, not 12"]


def test_a_new_league_asks_for_gem_data_and_a_review_and_a_wiki_update(session):
    log(session, "poe.ninja", 5)
    log(session, "wiki", 60)
    assert not wiki_sync.is_due(session) and header_warning(session) is None
    session.add(League(id="Covens", name="Covens", active=False, first_seen_at=NOW - timedelta(days=30)))
    session.add(League(id="Next", name="Next", is_current=True, first_seen_at=NOW + timedelta(days=30)))
    session.add(Patch(name="Next", is_current=True, needs_review=True))
    session.commit()
    assert wiki_sync.is_due(session)
    assert header_warning(session) == "Check Gem data file, Next game data"


def test_a_new_database_does_not_ask_for_gem_data(session):
    for name in ("Covens", "Standard"):
        session.add(League(id=name, name=name, is_current=name == "Covens", first_seen_at=NOW + timedelta(days=30)))
    session.commit()
    assert state(session, "Gem data file").state == "ok"


def test_a_reward_without_a_weight_is_flagged(session, monkeypatch):
    monkeypatch.setattr(wiki_sync, "LISTS", [])
    patch = Patch(name="Next", is_current=True)
    patch.kingsmarch_rewards = [KingsmarchReward(port="Pondium", name="Runegraft of Newness", weight=0, note=NO_WEIGHT_NOTE)]
    session.add(patch)
    session.commit()
    message = wiki_sync.run_sync(session, fake_wiki()).message
    assert "CHECK: Kingsmarch weights: Runegraft of Newness has no drop weight" in message
    patch.kingsmarch_rewards[0].weight = 5
    session.commit()
    assert "Kingsmarch weights: none missing" in wiki_sync.run_sync(session, fake_wiki()).message


def test_page_and_header(session):
    from app.main import app

    with TestClient(app) as tc:
        for r in REFRESHES:
            log(session, r.source, 5)
        page = tc.get("/refreshes").text
        assert "No failures or gaps" in page and "⚠" not in page
        log(session, "poe.ninja", 1, ok=False, message="<b>boom</b>")
        forget()  # the header is remembered for a minute
        assert "&lt;b&gt;boom" in tc.get("/refreshes").text
        assert "⚠ Check poe.ninja" in tc.get("/").text


def test_refresh_buttons(monkeypatch):
    from app.main import app
    from app.routers import admin

    ran = []
    monkeypatch.setattr(admin, "refresh_now", ran.append)
    sources = [r.source for r in REFRESHES]
    with TestClient(app) as tc:
        assert "refresh-form" not in tc.get("/refreshes").text
        assert "/admin/login" in str(tc.post("/admin/refresh", data={"source": "all"}).url) and ran == []
        tc.post("/admin/login", data={"password": "test-pass"})
        page = tc.get("/refreshes").text
        assert all(f'name="source" value="{s}"' in page for s in ["all", *sources])
        assert tc.post("/admin/refresh", data={"source": "poedb"}).url.path == "/refreshes" and ran == ["poedb"]
        tc.post("/admin/refresh", data={"source": "all"})
        assert ran == ["poedb", *sources]
        assert tc.post("/admin/refresh", data={"source": "nope"}).status_code == 400
        with scheduler.running:
            assert "already running" in tc.post("/admin/refresh", data={"source": "wiki"}).text
        assert len(ran) == 1 + len(sources)
        tc.post("/admin/refresh", data={"source": "wiki"})  # the lock was let go
        assert ran[-1] == "wiki"


@pytest.mark.parametrize("source", [r.source for r in REFRESHES])
def test_refresh_now_reads_only_that_source_even_when_not_due(session, monkeypatch, source):
    def refused(*args, **kwargs):
        raise RuntimeError("refused")

    class Refuses:
        def __getattr__(self, name):
            return (lambda: None) if name == "close" else refused

    session.add(Patch(name="Now", is_current=True))
    for r in REFRESHES:
        log(session, r.source, 1)
    monkeypatch.setattr(scheduler, "NinjaClient", Refuses)
    monkeypatch.setattr(scheduler, "WikiClient", Refuses)
    monkeypatch.setattr(scry_sources, "SOURCES", [(name, sync, Refuses) for name, sync, _ in scry_sources.SOURCES])
    scheduler.refresh_now(source)
    session.expire_all()
    failed = session.query(FetchLog).filter_by(ok=False).all()
    assert [x.source for x in failed] == [source] and "refused" in failed[0].message
