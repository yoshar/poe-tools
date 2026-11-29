"""T0 uniques: the hand-maintained tier 0 list, priced from poe.ninja."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.ingest import run_fetch
from app.models import Patch
from app.patches import copy_patch
from app.seed import T0_UNIQUES, seed_if_empty


@pytest.fixture
def client(session, ninja_client):
    seed_if_empty(session)
    run_fetch(session, ninja_client)
    from app.main import app

    with TestClient(app) as tc:
        yield tc


def priced(data):
    return [(u["name"], u["variant"]) for u in data["uniques"] if u["chaos"] is not None]


def test_lists_t0_uniques_with_plain_prices(client):
    data = client.get("/api/tools/t0-uniques").json()
    assert data["league"] == "Covens"
    # Only T0s (not Original Sin etc.); Mageblood's foil 5-flask, corrupted Headhunter and 6L Soul Taker are left out.
    assert priced(data) == [
        ("Mageblood", "4 Flasks"),
        ("Headhunter", None),
        ("Mageblood", "2 Flasks"),
        ("Soul Taker", None),
        ("Varunastra", None),
    ]
    hh = next(u for u in data["uniques"] if u["name"] == "Headhunter")
    assert hh["divines"] == pytest.approx(208.6, rel=1e-3)
    assert hh["item_class"] == "Belt" and hh["listing_count"] == 217 and hh["warnings"] == []
    assert hh["item"]["wiki_url"] == "https://www.poewiki.net/wiki/Headhunter"
    va = next(u for u in data["uniques"] if u["name"] == "Varunastra")
    assert va["warnings"] and va["note"].startswith("T0 by Inscribed Ultimatum")
    assert data["weak_count"] == 1
    # Every T0 without a price still gets a row, after the priced ones.
    assert "Reefbane" in data["missing"] and data["uniques"][-1]["chaos"] is None
    assert len(data["uniques"]) == len(T0_UNIQUES) + 1  # Mageblood has two variants


def test_list_follows_the_current_patch(client, session):
    covens = session.scalar(select(Patch).where(Patch.is_current))
    new = copy_patch(session, covens, "Mirage")
    assert len(new.t0_uniques) == len(T0_UNIQUES)
    new.t0_uniques = [u for u in new.t0_uniques if u.name != "Mageblood"]
    session.commit()
    data = client.get("/api/tools/t0-uniques").json()
    assert "Mageblood" not in {u["name"] for u in data["uniques"]}


def test_admin_adds_and_removes_t0(client, session):
    client.post("/admin/login", data={"password": "test-pass"})
    pid = session.scalar(select(Patch.id).where(Patch.is_current))
    client.post(f"/admin/patches/{pid}/t0", data={"name": "Original Sin", "base_type": "Amethyst Ring", "item_class": "Ring"})
    data = client.get("/api/tools/t0-uniques").json()
    assert priced(data)[0] == ("Original Sin", None)
    page = client.get(f"/admin/patches/{pid}").text
    assert "T0 uniques (19)" in page


def test_page_renders(client):
    r = client.get("/tools/t0-uniques")
    assert r.status_code == 200 and "T0 Uniques" in r.text and "Headhunter" in r.text
    assert "Every unique worth at least" not in r.text
    assert "/tools/t0-uniques" in client.get("/").text
