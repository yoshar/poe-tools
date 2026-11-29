"""T0 uniques: plain uniques at or above a divine cutoff."""
import pytest
from fastapi.testclient import TestClient

from app.ingest import run_fetch
from app.seed import seed_if_empty


@pytest.fixture
def client(session, ninja_client):
    seed_if_empty(session)
    run_fetch(session, ninja_client)
    from app.main import app

    with TestClient(app) as tc:
        yield tc


def names(data):
    return [(u["name"], u["variant"]) for u in data["uniques"]]


def test_default_cutoff_lists_plain_uniques_most_expensive_first(client):
    data = client.get("/api/tools/t0-uniques").json()
    assert data["league"] == "Covens" and data["min_divines"] == 50
    # Foulborn, foil (itemClass 10), corrupted and 6-link lines are left out; jewels are included too.
    assert names(data) == [
        ("Original Sin", None),
        ("Mageblood", "4 Flasks"),
        ("Headhunter", None),
        ("Stranglegasp", None),
        ("The Golden Charlatan", None),
        ("Mageblood", "2 Flasks"),
    ]
    hh = next(u for u in data["uniques"] if u["name"] == "Headhunter")
    assert hh["divines"] == pytest.approx(208.6, rel=1e-3)
    assert hh["category"] == "Accessory" and hh["listing_count"] == 217 and hh["warnings"] == []
    assert hh["item"]["wiki_url"] == "https://www.poewiki.net/wiki/Headhunter"
    gc = next(u for u in data["uniques"] if u["name"] == "The Golden Charlatan")
    assert gc["listing_count"] == 7 and gc["warnings"]  # weak price is flagged
    assert data["weak_count"] == 1


def test_cutoff_can_be_changed(client):
    data = client.get("/api/tools/t0-uniques", params={"min_div": "25"}).json()
    assert ("Uzaza's Valley", None) in names(data) and ("Kingmaker", None) in names(data)
    data = client.get("/api/tools/t0-uniques", params={"min_div": "1000"}).json()
    assert names(data) == [("Original Sin", None)]
    assert client.get("/api/tools/t0-uniques", params={"min_div": "x"}).status_code == 400
    assert client.get("/api/tools/t0-uniques", params={"min_div": "-1"}).status_code == 400


def test_page_renders(client):
    r = client.get("/tools/t0-uniques")
    assert r.status_code == 200 and "T0 Uniques" in r.text and "Original Sin" in r.text
    assert "/tools/t0-uniques" in client.get("/").text
