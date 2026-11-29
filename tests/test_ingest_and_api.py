import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from datetime import timedelta

from sqlalchemy import update

from app.ingest import refresh_currency, run_fetch
from app.models import ItemPrice, League, Patch, PriceHistory, utcnow
from app.patches import copy_patch
from app.ninja import NinjaClient, parse_exchange_overview
from app.seed import seed_if_empty
from tests.conftest import fake_ninja_transport
from tests.fixtures import ninja as fx


def test_exchange_parse_converts_divine_rate():
    r = parse_exchange_overview(fx.DIVINATION_CARDS)
    assert r.chaos_per_divine == pytest.approx(1 / 0.006696)
    gp = next(l for l in r.lines if l.name == "The Garish Power")
    assert gp.chaos_value == 29.67 and gp.volume_chaos == 2759


def test_fetch_only_current_league(session):
    calls = []
    client = NinjaClient(transport=fake_ninja_transport(calls=calls))
    log = run_fetch(session, client)
    assert log.ok, log.message
    assert session.scalar(select(func.count()).select_from(League)) == 4
    assert session.get(League, "Covens").is_current
    assert not session.get(League, "Standard").is_current
    assert all("league=Covens" in u for u in calls if "overview" in u)
    assert session.scalar(select(func.count()).select_from(ItemPrice).where(ItemPrice.league_id != "Covens")) == 0
    n = session.scalar(
        select(func.count()).select_from(ItemPrice).where(ItemPrice.category.in_(["UniqueJewel", "DivinationCard"]))
    )
    assert n == len(fx.UNIQUE_JEWELS["lines"]) + 2


def test_fetch_stores_prices_and_history(session, ninja_client):
    log = run_fetch(session, ninja_client)
    assert log.ok, log.message
    # The divine rate comes from the Currency exchange, not the Divination Card one.
    assert session.get(League, "Covens").chaos_per_divine == pytest.approx(1 / 0.0066)
    ui = session.scalar(select(ItemPrice).where(ItemPrice.name == "Unnatural Instinct", ItemPrice.corrupted.is_(False)))
    assert ui.icon.endswith("UnnaturalInstinct.png")
    assert ui.details["explicit"][0].startswith("Allocated Small Passive")
    assert ui.details["implicit"] == []  # optional mods are left out
    # A second run within the hour updates prices but adds no history rows.
    h1 = session.scalar(select(func.count()).select_from(PriceHistory))
    run_fetch(session, ninja_client)
    assert session.scalar(select(func.count()).select_from(PriceHistory)) == h1


NEW_LEAGUES = [{"id": "Mirage", "name": "Mirage"}, {"id": "Hardcore Mirage", "name": "Hardcore Mirage"}] + fx.LEAGUES[2:]


def test_new_league_copies_patch_for_review(session):
    seed_if_empty(session)
    run_fetch(session, NinjaClient(transport=fake_ninja_transport()))
    run_fetch(session, NinjaClient(transport=fake_ninja_transport(leagues=NEW_LEAGUES)))
    assert session.get(League, "Covens").active is False
    assert session.get(League, "Mirage").is_current
    assert not session.get(League, "Covens").is_current
    patch = session.scalar(select(Patch).where(Patch.is_current))
    assert patch.name == "Mirage" and patch.needs_review
    assert len(patch.garish_outcomes) == 14
    # A third run in the same league changes nothing.
    run_fetch(session, NinjaClient(transport=fake_ninja_transport(leagues=NEW_LEAGUES)))
    assert session.scalar(select(func.count()).select_from(Patch)) == 2


def test_new_league_uses_patch_made_ahead_of_time(session):
    seed_if_empty(session)
    run_fetch(session, NinjaClient(transport=fake_ninja_transport()))
    covens = session.scalar(select(Patch).where(Patch.is_current))
    ready = copy_patch(session, covens, "Mirage", make_current=False)
    ready.garish_outcomes = ready.garish_outcomes[:3]
    session.commit()
    run_fetch(session, NinjaClient(transport=fake_ninja_transport(leagues=NEW_LEAGUES)))
    patch = session.scalar(select(Patch).where(Patch.is_current))
    assert patch.id == ready.id and not patch.needs_review and len(patch.garish_outcomes) == 3


def test_refresh_currency_is_throttled(session):
    calls = []
    client = NinjaClient(transport=fake_ninja_transport(calls=calls))
    run_fetch(session, client)
    n = len(calls)
    league = refresh_currency(session, client)  # just fetched, so no new request
    assert len(calls) == n and league.id == "Covens"
    session.execute(update(ItemPrice).where(ItemPrice.category == "Currency").values(updated_at=utcnow() - timedelta(minutes=10)))
    session.commit()
    league = refresh_currency(session, client)
    assert len(calls) == n + 1 and "type=Currency" in calls[-1]
    assert league.chaos_per_divine == pytest.approx(1 / 0.0066)


@pytest.fixture
def client(session, ninja_client):
    seed_if_empty(session)
    run_fetch(session, ninja_client)
    from app.main import app

    with TestClient(app) as tc:
        yield tc


def test_api_uses_plain_jewels_and_ninja_card_price(client):
    r = client.get("/api/tools/garish-power")
    assert r.status_code == 200
    ev = r.json()
    assert ev["league"] == "Covens"
    ui = next(j for j in ev["jewels"] if j["name"] == "Unnatural Instinct")
    assert ui["chaos"] == 800  # not the Foulborn or corrupted lines
    assert ui["item"]["icon"].endswith("UnnaturalInstinct.png")
    assert ui["item"]["wiki_url"] == "https://www.poewiki.net/wiki/Unnatural_Instinct"
    assert ui["item"]["details"]["flavour"].startswith('"I don')
    lf = next(j for j in ev["jewels"] if j["name"] == "Lioneye's Fall")
    assert lf["item"]["wiki_url"] == "https://www.poewiki.net/wiki/Lioneye's_Fall"
    assert ev["card_price_used"] == 29.67
    assert ev["cost"] == pytest.approx(118.68)
    assert ev["avg_value"] == pytest.approx(1773 / 14)
    assert ev["missing"] == []


def test_api_override_and_validation(client):
    ev = client.get("/api/tools/garish-power", params={"card_price": "40"}).json()
    assert ev["cost"] == 160 and ev["card_price_overridden"] is True
    assert client.get("/api/tools/garish-power", params={"card_price": "abc"}).status_code == 400


def test_page_shows_current_league_and_rate(client):
    r = client.get("/tools/garish-power")
    assert r.status_code == 200 and "The Garish Power" in r.text
    assert "Covens" in r.text and "151.5" in r.text  # nav bar league and divine rate
    assert "Hardcore Covens" not in r.text
    assert "Use poe.ninja price" in r.text
    assert client.get("/").status_code == 200
    assert client.get("/api/league").json()["league"] == "Covens"


def test_admin_requires_login_and_edits_patch(client):
    assert client.get("/admin", follow_redirects=False).headers["location"] == "/admin/login"
    assert client.post("/admin/login", data={"password": "wrong"}, follow_redirects=False).headers["location"].endswith("error=1")
    client.post("/admin/login", data={"password": "test-pass"})
    assert client.get("/admin").status_code == 200

    r = client.post("/admin/patches", data={"name": "3.28"}, follow_redirects=False)
    new_url = r.headers["location"]
    page = client.get(new_url).text
    assert "Unnatural Instinct" in page and "Changes since Covens" in page

    pid = new_url.rsplit("/", 1)[1]
    client.post(f"/admin/patches/{pid}/garish", data={"name": "New Jewel", "base_type": "Cobalt Jewel"})
    assert "+ New Jewel" in client.get(new_url).text
    ev = client.get("/api/tools/garish-power").json()
    assert "New Jewel" in ev["missing"]  # the new patch is current and has no price yet

    csv_text = client.get(f"/admin/patches/{pid}/garish.csv").text
    assert csv_text.splitlines()[0] == "name,base_type"
    client.post(f"/admin/patches/{pid}/garish.csv", files={"file": ("x.csv", "name,base_type\nWitchbane,Cobalt Jewel\n")})
    ev = client.get("/api/tools/garish-power").json()
    assert [j["name"] for j in ev["jewels"]] == ["Witchbane"]
