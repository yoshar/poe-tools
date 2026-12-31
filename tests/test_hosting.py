"""What hosting needs: safe secrets, limited logins, saved answers, and the URLs the host's scheduler calls."""
import dataclasses
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from app import auth, scheduler
from app.config import DEV_SECRET_KEY, check_secrets, settings
from app.ingest import run_fetch
from app.main import app
from app.models import Patch, SavedResult
from app.seed import seed_if_empty
from app.tools import gems, kingsmarch

TOKEN = {"Authorization": "Bearer test-refresh-token"}
GEMS = "/api/tools/gem-corruption"


@pytest.fixture
def client(session, ninja_client):
    seed_if_empty(session)
    run_fetch(session, ninja_client)
    auth._failures.clear()
    return TestClient(app)


@pytest.fixture
def worked_out(monkeypatch):
    """How many times the gem list was really calculated."""
    calls, real = [], gems.market_for_league
    monkeypatch.setattr(gems, "market_for_league", lambda *a, **k: calls.append(k) or real(*a, **k))
    return calls


# --- secrets

GOOD = {"local_dev": False, "secret_key": "k" * 32, "admin_password": "p" * 12, "refresh_token": "t" * 32}


@pytest.mark.parametrize("change,named", [
    ({"secret_key": DEV_SECRET_KEY}, "SECRET_KEY"),
    ({"secret_key": "short"}, "SECRET_KEY"),
    ({"admin_password": "admin"}, "ADMIN_PASSWORD"),
    ({"refresh_token": "short"}, "REFRESH_TOKEN"),
])
def test_weak_secrets_stop_the_start_except_locally(change, named):
    bad = dataclasses.replace(settings, **{**GOOD, **change})
    with pytest.raises(SystemExit, match=named):
        check_secrets(bad)
    check_secrets(dataclasses.replace(bad, local_dev=True))


def test_good_secrets_or_no_admin_are_fine():
    check_secrets(dataclasses.replace(settings, **GOOD))
    check_secrets(dataclasses.replace(settings, **{**GOOD, "admin_password": None, "secret_key": DEV_SECRET_KEY}))


# --- login


def _login(client, password, address="1.1.1.1"):
    return client.post("/admin/login", data={"password": password}, headers={"X-Test-IP": address}, follow_redirects=False)


def test_login_locks_an_address_after_five_wrong_passwords(client, monkeypatch):
    monkeypatch.setattr(auth, "settings", dataclasses.replace(settings, client_ip_header="X-Test-IP"))
    for _ in range(5):
        assert _login(client, "wrong").status_code == 303
    r = _login(client, "test-pass")
    assert r.status_code == 429 and "Too many wrong passwords" in r.text
    assert _login(client, "test-pass", "2.2.2.2").headers["location"] == "/admin"
    now = auth.time.monotonic()
    monkeypatch.setattr(auth.time, "monotonic", lambda: now + auth.FAILURE_WINDOW + 1)
    assert _login(client, "test-pass").headers["location"] == "/admin"


# --- saved answers


def test_gem_list_is_worked_out_once_until_prices_change(client, session, ninja_client, worked_out):
    first = client.get(GEMS).json()
    assert client.get(GEMS).json() == first and first["gems"]
    assert len(worked_out) == 1
    run_fetch(session, ninja_client)
    client.get(GEMS)
    assert len(worked_out) == 2


def test_changed_odds_are_used_at_once(client, session, worked_out):
    before = client.get(GEMS).json()
    patch = session.query(Patch).filter_by(is_current=True).one()
    patch.gem_rules = {"level": 90}
    session.commit()
    assert client.get(GEMS).json() != before and len(worked_out) == 2


def test_an_open_page_gets_an_empty_answer_when_nothing_changed(client, session, ninja_client, worked_out):
    tag = client.get(GEMS).headers["etag"]
    again = client.get(GEMS, headers={"If-None-Match": tag})
    assert again.status_code == 304 and not again.content
    run_fetch(session, ninja_client)
    assert client.get(GEMS, headers={"If-None-Match": tag}).status_code == 200


def test_own_costs_never_make_the_server_go_through_every_gem(client, worked_out):
    client.get(GEMS)
    client.get(GEMS, params={"vaal_cost": "500"})
    client.get(GEMS + "/gem", params={"name": "Grace", "vaal_cost": "500"})
    assert len(worked_out) == 1


def test_works_with_and_without_gzip(client):
    zipped = client.get(GEMS, headers={"Accept-Encoding": "gzip"})
    plain = client.get(GEMS, headers={"Accept-Encoding": "identity"})
    assert zipped.headers["content-encoding"] == "gzip" and "content-encoding" not in plain.headers
    assert zipped.json() == plain.json()


def test_repeated_questions_are_answered_from_memory_until_an_edit(client, session, monkeypatch):
    calls, real = [], kingsmarch.evaluate_for_league
    monkeypatch.setattr(kingsmarch, "evaluate_for_league", lambda *a: calls.append(a) or real(*a))
    url = "/api/tools/kingsmarch"
    assert client.get(url).json() == client.get(url).json() and len(calls) == 1
    client.get(url, params={"value": "2000000"})
    assert len(calls) == 2
    client.post("/admin/logout")
    client.get(url)
    assert len(calls) == 3


# --- the host's scheduler


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer nope"}, {"Authorization": "Bearer "}])
def test_internal_urls_are_hidden_without_the_token(client, headers):
    assert client.post("/internal/refresh", headers=headers).status_code == 404
    assert client.get("/internal/backup", headers=headers).status_code == 404


def test_refresh_runs_every_job_and_saves_the_gem_lists(client, session, monkeypatch, worked_out):
    ran = []

    def broken():
        ran.append("fetch")
        raise RuntimeError("boom")

    broken.__name__ = "fetch_job"
    monkeypatch.setattr(scheduler, "fetch_job", broken)
    monkeypatch.setattr(scheduler, "wiki_job", lambda: ran.append("wiki"))
    monkeypatch.setattr(scheduler, "sources_job", lambda: ran.append("sources"))
    assert client.post("/internal/refresh", headers=TOKEN).json() == {"ok": True}
    assert ran == ["fetch", "wiki", "sources"]
    assert session.query(SavedResult).count() == 2
    client.get(GEMS)
    assert len(worked_out) == 1


@pytest.mark.skipif(not shutil.which("pg_dump"), reason="needs pg_dump")
def test_backup_is_a_readable_dump(client, tmp_path):
    r = client.get("/internal/backup", headers=TOKEN)
    assert r.status_code == 200 and int(r.headers["content-length"]) == len(r.content)
    (tmp_path / "b.dump").write_bytes(r.content)
    listed = subprocess.run(["pg_restore", "--list", tmp_path / "b.dump"], capture_output=True, text=True, check=True).stdout
    assert "TABLE DATA public patches" in listed and "TABLE DATA public saved_results" not in listed
