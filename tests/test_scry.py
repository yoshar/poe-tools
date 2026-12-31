"""Best map to scry: reading poedb and wraeclast.cards, ranking maps, and editing maps by hand."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import scry_sources as src
from app.card_art import EXCEPTIONS, card_art
from app.ingest import run_fetch
from app.models import DivCard, DropLeague, FetchLog, ItemPrice, League, Patch, ScryMap
from app.ninja import NinjaClient
from app.patches import copy_patch, scry_diff
from app.saved import forget
from app.seed import seed_if_empty
from app.tools.scry import Weight, combine_weights, rate_card
from tests.conftest import fake_ninja_transport
from tests.fixtures import scry as fx

PRICES = {"The Doctor": (5700, 120000), "Rebirth and Renewal": (230, 5000), "Brush, Paint and Palette": (5, 100),
          "Rain of Chaos": (0.3, 9000), "Her Mask": (300, 5000), "The Mayor": (900, 5000), "Damnation": (20000, 40000),
          "Fire Of Unknown Origin": (9000, 40000)}


@pytest.fixture(autouse=True)
def small_snapshot(monkeypatch):
    """Start from an empty snapshot, so the tests see only their own maps."""
    monkeypatch.setattr(src, "load_snapshot", lambda: {"maps": [], "cards": {}})


def sync_poedb(session, maps=fx.MAPS, calls=None, **kw):
    client = src.PoedbClient(transport=fx.poedb_transport(maps, calls=calls, **kw), pause=0)
    return src.run_sync(session, "poedb", src.sync_poedb, client)


def sync_drops(session, leagues=fx.LEAGUES, calls=None):
    client = src.WraeclastClient(transport=fx.wraeclast_transport(leagues, calls))
    return src.run_sync(session, "wraeclast.cards", src.sync_wraeclast, client)


@pytest.fixture
def client(session, monkeypatch):
    seed_if_empty(session)
    monkeypatch.setattr(src, "MAX_LOOKUPS", 100)
    cards = {
        "core": {"primary": "chaos", "rates": {"divine": 0.0066}},
        "items": [{"id": n, "name": n} for n in PRICES],
        "lines": [{"id": n, "primaryValue": p, "volumePrimaryValue": v} for n, (p, v) in PRICES.items()],
    }
    run_fetch(session, NinjaClient(base_url="https://poe.ninja", transport=fake_ninja_transport(cards=cards)))
    sync_poedb(session)
    sync_drops(session)
    from app.main import app

    with TestClient(app) as tc:
        yield tc


def scry_map(session, name):
    session.expire_all()
    return session.scalar(select(ScryMap).join(Patch).where(Patch.is_current, ScryMap.name == name))


def card(data, map_name, card_name):
    m = next(m for m in data["maps"] if m["name"] == map_name)
    return next(c for c in m["cards"] if c["name"] == card_name)


# ------------------------------------------------------------------ parsing


def test_reads_poedb_page():
    page = src.parse_cards_page(fx.cards_page())
    assert page["areas"]["Burial Chambers"] == {"page": "Burial_Chambers", "cards": ["The Doctor", "Rebirth and Renewal", "Her Mask"]}
    assert page["cards"]["The Doctor"] == {"stack_size": 8, "reward": "Headhunter", "disabled": False}
    assert page["cards"]["Brush, Paint and Palette"]["reward"] == "Level 1 Gem\nCorrupted"
    assert page["cards"]["Three Faces in the Dark"] == {"stack_size": 7, "reward": "3x Vaal Orb", "disabled": False}
    assert page["cards"]["Her Mask"]["disabled"]


def test_committed_snapshot_is_complete(monkeypatch):
    monkeypatch.undo()
    snap = src.load_snapshot()
    kinds = {m["name"]: m["kind"] for m in snap["maps"]}
    assert len(kinds) >= 130 and set(kinds.values()) == {"map", "unique", "other"}
    assert (kinds["Burial Chambers"], kinds["Cortex"], kinds["Citadel"], kinds["Vaal Temple"]) == ("map", "unique", "other", "other")
    assert all(c in snap["cards"] for m in snap["maps"] for c in m["cards"])


# ------------------------------------------------------------------ weights


def leagues(*rows):
    return [DropLeague(id=n, name=n, historical=h, generated_at=n, counts=c, observed_total=sum(c.values())) for n, h, c in rows]


def test_weights_add_all_leagues_together():
    w = combine_weights(leagues(("1", True, {"Rain of Chaos": 3000, "A": 30, "Rest": 96970}),
                                ("2", False, {"Rain of Chaos": 1500, "A": 14, "Rest": 48486})))
    assert w["Rain of Chaos"].weight == pytest.approx(121400)
    assert w["A"].seen == 44 and w["A"].weight == pytest.approx(121400 * (44 / 4500) ** 1.5) and not w["A"].changed


def test_weights_match_wraeclast_cards_own_estimates():
    """Real Covens counts (2026-12-24) against the weights wraeclast.cards works out from them."""
    seen = {"Rain of Chaos": 37861, "The Doctor": 83, "The Apothecary": 61, "A Chilling Wind": 647, "A Dab of Ink": 947}
    w = combine_weights(leagues(("1", False, seen | {"Rest": 1_016_000})))
    assert {n: round(w[n].weight) for n in seen} == {
        "Rain of Chaos": 121400, "The Doctor": 12, "The Apothecary": 8, "A Chilling Wind": 271, "A Dab of Ink": 480}


def test_new_card_is_not_diluted_by_leagues_before_it():
    w = combine_weights(leagues(("1", True, {"Rain of Chaos": 5000, "Rest": 95000}),
                                ("2", False, {"Rain of Chaos": 5000, "New": 100, "Rest": 94900})))
    assert w["New"].weight == pytest.approx(121400 * (100 / 5000) ** 1.5)


def test_reweighted_and_disabled_cards_use_only_the_running_league():
    w = combine_weights(leagues(*[(lg["name"], lg["historical"], lg["counts"]) for lg in fx.LEAGUES]))
    assert w["Rebirth and Renewal"].changed and w["Rebirth and Renewal"].seen == 16
    assert w["Her Mask"].weight == 0
    assert not w["The Doctor"].changed and w["The Doctor"].seen == 150


def test_small_new_league_does_not_overrule_the_old_ones():
    """A few hundred cards into a league, a rare card not having been seen yet means nothing."""
    w = combine_weights(leagues(("1", True, {"Rain of Chaos": 34000, "The Doctor": 80, "Rest": 965920}),
                                ("2", False, {"Rain of Chaos": 17, "Rest": 483})))
    assert w["The Doctor"].weight == pytest.approx(13.8, rel=0.02) and not w["The Doctor"].changed


# ------------------------------------------------------------------ ranking


def test_ranks_scryable_maps(client):
    data = client.get("/api/tools/scry?skip_weak=false").json()
    names = [m["name"] for m in data["maps"]]
    assert names[:2] == ["Burial Chambers", "Phantasmagoria"]
    assert "Citadel" not in names and "Cortex" not in names  # special and unique maps can't be scried
    best = data["maps"][0]
    assert best["score"] == 100 and best["raw_score"] == pytest.approx(sum(c["value"] for c in best["cards"]))
    assert sum(c["share"] for c in best["cards"]) == pytest.approx(1)
    doctor = card(data, "Burial Chambers", "The Doctor")
    assert doctor["value"] == pytest.approx(doctor["weight"] * 5700)
    assert doctor["item"]["details"] == {"card": {
        "art": "https://web.poecdn.com/image/divination-card/TheDoctor.png", "stack_size": 8, "reward": ["Headhunter"]}}
    rebirth = card(data, "Burial Chambers", "Rebirth and Renewal")
    assert rebirth["changed"] and rebirth["warnings"]  # seen 16 times
    assert card(data, "Burial Chambers", "Her Mask")["status"] == "disabled"
    assert card(data, "Phantasmagoria", "The Mayor")["status"] == "no_data"
    assert card(data, "Filler 1", "Rain of Chaos")["status"] == "cheap"
    assert data["weights"]["leagues"] == ["Allflame", "Covens"] and data["weights"]["cards_seen"] == 2_000_000


def test_cards_without_data_count_at_an_assumed_weight(client, session):
    sync_poedb(session, fx.MAPS | {"Necropolis": ["Damnation"], "Villa": ["Fire Of Unknown Origin"]})
    data = client.get("/api/tools/scry").json()
    damnation = card(data, "Necropolis", "Damnation")
    assert damnation["assumed"] and damnation["weight"] == 1 and damnation["status"] == "counted"
    assert damnation["value"] == 20000 and not damnation["warnings"]
    fire = card(data, "Villa", "Fire Of Unknown Origin")
    assert fire["assumed"] and fire["weight"] == 10 and fire["value"] == 90000
    assert "Damnation is counted at a weight of 1, Fire Of Unknown Origin is counted at a weight of 10" in client.get("/tools/scry").text


def test_assumed_weights_are_edited_in_admin(client, session):
    client.post("/admin/login", data={"password": "test-pass"})
    sync_poedb(session, fx.MAPS | {"Necropolis": ["Damnation"], "Villa": ["Fire Of Unknown Origin"]})
    patch = session.scalar(select(Patch).where(Patch.is_current))
    url = f"/admin/patches/{patch.id}/scry"
    page = client.get(url).text
    assert all(f'aria-label="Weight of {c}"' in page for c in ("Damnation", "Fire Of Unknown Origin", "The Mayor"))
    assert 'aria-label="Weight of The Doctor"' not in page and 'value="10"' in page

    form = {"card": ["Damnation", "Fire Of Unknown Origin", "The Mayor"], "weight": ["2.5", "", "4"]}
    assert client.post(f"{url}/weights", data=form, follow_redirects=False).status_code == 303
    data = client.get("/api/tools/scry").json()
    assert card(data, "Necropolis", "Damnation")["weight"] == 2.5
    assert card(data, "Phantasmagoria", "The Mayor")["weight"] == 4
    assert card(data, "Villa", "Fire Of Unknown Origin")["status"] == "no_data"
    for bad in ("x", "-1", "nan"):
        assert client.post(f"{url}/weights", data={"card": ["Damnation"], "weight": [bad]}).status_code == 400
    session.expire_all()
    assert copy_patch(session, patch, "Next").assumed_weights == {"Damnation": 2.5, "The Mayor": 4}
    session.rollback()
    client.post(f"{url}/weights", data={"card": ["Damnation"], "weight": [""]})  # none at all doesn't bring back the defaults
    assert card(client.get("/api/tools/scry").json(), "Necropolis", "Damnation")["status"] == "no_data"
    assert "is counted at a weight" not in client.get("/tools/scry").text


def test_measured_weight_beats_the_assumed_one(client, session):
    sync_poedb(session, fx.MAPS | {"Necropolis": ["Damnation"]})
    seen = [fx.LEAGUES[0], fx.LEAGUES[1] | {"counts": fx.LEAGUES[1]["counts"] | {"Damnation": 70}, "generated_at": "2026-12-31"}]
    sync_drops(session, seen)
    damnation = card(client.get("/api/tools/scry").json(), "Necropolis", "Damnation")
    assert not damnation["assumed"] and damnation["weight"] > 5


def price_row(name, chaos, volume=1e6):
    return ItemPrice(name=name, chaos_value=chaos, volume_chaos=volume)


CURRENCY = {p.name: p for p in [price_row("Divine Orb", 150), price_row("Vaal Orb", 14), price_row("Mirror of Kalandra", 90000),
                                price_row("Mirror Shard", 4500), price_row("Tainted Orb", 60, volume=20),
                                price_row("Reflecting Mist", 3200, volume=19500)]}


def rate(stack, reward, market=None, volume=1e6):
    info = DivCard(name="Card", stack_size=stack, reward=reward, disabled=False)
    price = price_row("Card", market, volume) if market is not None else None
    return rate_card("Card", info, price, Weight(100, 1000), 4.5, True, CURRENCY)


def test_currency_cards_are_worth_what_they_give():
    gift = rate(1, "5x Divine Orb", market=300, volume=2)
    assert (gift.price, gift.market_price, gift.status, gift.warnings) == (750, 300, "counted", [])
    assert gift.derived == "5x Divine Orb for 1 card"
    assert rate(7, "3x Vaal Orb").price == pytest.approx(6)  # also without a price of its own
    assert rate(3, "Divine Orb").price == 50
    assert "Tainted Orb traded" in rate(1, "Tainted Orb").warnings[0]
    lake = rate(8, "Reflecting Mist", market=205)  # expensive, so few trades add up to a lot of chaos
    assert lake.price == 400 and lake.status == "counted" and "Fewer than 10 Reflecting Mist traded" in lake.warnings[0]


@pytest.mark.parametrize("reward", ["Mirror of Kalandra", "3x Mirror Shard", "5x Currency", "Divine Orb\nCorrupted", ""])
def test_other_cards_keep_their_market_price(reward):
    row = rate(9, reward, market=8000)
    assert row.price == 8000 and row.derived is None


def test_currency_card_on_the_page(client, session):
    sync_poedb(session, fx.MAPS | {"Beach": ["Brother's Gift"]})
    counts = fx.LEAGUES[1]["counts"] | {"Brother's Gift": 200}
    sync_drops(session, [fx.LEAGUES[0], fx.LEAGUES[1] | {"counts": counts, "generated_at": "2026-12-31"}])
    gift = card(client.get("/api/tools/scry").json(), "Beach", "Brother's Gift")
    assert gift["price"] == pytest.approx(5 * 151.5) and gift["status"] == "counted" and gift["market_price"] is None


def test_card_pictures(monkeypatch):
    base = "https://web.poecdn.com/image/divination-card/"
    assert card_art("Brush, Paint and Palette") == base + "BrushPaintAndPalette.png"
    assert card_art("Jack in the Box") == base + "JackInTheBox.png"
    assert card_art("Brother's Gift") == base + "BrotherGift.png"
    assert card_art("Mawr Blaidd") is None
    monkeypatch.undo()
    assert set(EXCEPTIONS) <= set(src.load_snapshot()["cards"])


def test_cutoff_and_weak_prices(client):
    brush = lambda **q: card(client.get("/api/tools/scry", params=q).json(), "Phantasmagoria", "Brush, Paint and Palette")  # noqa: E731
    kept = brush(skip_weak=False)
    assert kept["status"] == "counted" and "100c traded" in kept["warnings"][0]
    assert brush(min_price=6)["status"] == "cheap"
    assert brush()["status"] == "weak"
    assert client.get("/api/tools/scry?min_price=x").status_code == 400
    assert card(client.get("/api/tools/scry?min_price=0").json(), "Filler 1", "Rain of Chaos")["status"] == "counted"


def test_page_renders_with_attribution(client):
    r = client.get("/tools/scry")
    assert r.status_code == 200 and "https://wraeclast.cards" in r.text and "navali-creations/wraeclast-cards" in r.text
    assert "/tools/scry" in client.get("/").text


# ------------------------------------------------------------------ syncing


def test_only_new_maps_and_changed_leagues_are_fetched_again(client, session):
    pages, files = [], []
    sync_poedb(session, fx.MAPS | {"New Map": ["The Doctor"]}, pages)
    assert pages == ["Divination_Cards", "New_Map"]
    sync_drops(session, calls=files)
    assert files == ["/data/drop-rates/index.json"]
    newer = [fx.LEAGUES[0], fx.LEAGUES[1] | {"generated_at": "2026-12-31T00:00:00Z"}]
    assert sync_drops(session, newer).message == "2 leagues, updated: Covens"


def test_hand_edits_stay_until_poedb_changes_that_map(client, session):
    client.post("/admin/login", data={"password": "test-pass"})
    pid = session.scalar(select(Patch.id).where(Patch.is_current))
    url = f"/admin/patches/{pid}/scry"
    burial, phant = scry_map(session, "Burial Chambers").id, scry_map(session, "Phantasmagoria").id
    client.post(f"{url}/{burial}", data={"cards": "Brush, Paint and Palette; The Doctor", "scryable": "true"})
    client.post(f"{url}/{phant}/remove")
    client.post(url, data={"name": "Handmade", "cards": "The Doctor; Misspelled"})
    page = client.get(url).text
    assert "edited" in page and "added by hand" in page and "check the spelling: Misspelled" in page

    sync_poedb(session)  # same as before: nothing is overwritten
    assert scry_map(session, "Burial Chambers").cards == ["Brush, Paint and Palette", "The Doctor"]
    assert scry_map(session, "Phantasmagoria").removed
    assert scry_map(session, "Handmade") is not None
    names = {m["name"] for m in client.get("/api/tools/scry").json()["maps"]}
    assert "Handmade" in names and "Phantasmagoria" not in names

    sync_poedb(session, fx.MAPS | {"Burial Chambers": ["Rain of Chaos"]})
    assert scry_map(session, "Burial Chambers").cards == ["Rain of Chaos"]
    assert scry_map(session, "Phantasmagoria").removed
    client.post(f"{url}/{phant}/reset")
    assert not scry_map(session, "Phantasmagoria").removed


def test_map_gone_from_poedb_is_removed(client, session):
    sync_poedb(session, {k: v for k, v in fx.MAPS.items() if k != "Phantasmagoria"})
    assert scry_map(session, "Phantasmagoria") is None


def test_broken_pages_leave_the_data_alone(client, session):
    row = sync_poedb(session, filler=0)
    assert row.message.startswith("Failed:") and not row.ok
    assert scry_map(session, "Burial Chambers") is not None
    assert sync_drops(session, []).message.startswith("Failed:")
    assert client.get("/api/tools/scry").json()["maps"]


def test_weekly_schedule(client, session):
    def ran(hours_ago, ok=True):
        session.add(FetchLog(source="poedb", started_at=src.utcnow() - timedelta(hours=hours_ago), ok=ok))
        session.commit()
        return src.is_due(session, "poedb")

    assert not src.is_due(session, "poedb") and src.is_due(session, "never ran")
    session.query(FetchLog).delete()
    session.query(League).update({"first_seen_at": src.utcnow() - timedelta(days=30)})
    assert ran(8 * 24)
    assert not ran(1, ok=False)  # failed an hour ago: wait
    session.query(FetchLog).delete()
    assert ran(7, ok=False)
    assert not ran(2)
    session.query(League).update({"first_seen_at": src.utcnow()})  # a new league
    assert src.is_due(session, "poedb")


def test_reads_show_on_the_refreshes_page(client, session):
    page = client.get("/refreshes").text
    assert "wraeclast.cards" in page and "poedb" in page
    sync_drops(session, [])
    forget()  # the header is remembered for a minute
    assert "lists no PoE1 leagues" in client.get("/refreshes").text
    assert "Check wraeclast.cards" in client.get("/").text


def test_map_of_unknown_kind_needs_a_look(client, session, monkeypatch):
    monkeypatch.setattr(src, "MAX_LOOKUPS", 0)
    run = sync_poedb(session, fx.MAPS | {"New Map": ["The Doctor"]})
    assert run.ok and "CHECK: Can New Map be scried?" in run.message
    scry_map(session, "New Map").scryable = True
    session.commit()
    assert "CHECK" not in sync_poedb(session, fx.MAPS | {"New Map": ["The Doctor"]}).message


def test_new_patch_copies_maps(client, session):
    old = session.scalar(select(Patch).where(Patch.is_current))
    new = copy_patch(session, old, "Next")
    session.commit()
    assert scry_diff(new, old) == {"added": [], "removed": []}
    sync_poedb(session, fx.MAPS | {"Burial Chambers": ["The Doctor", "Rain of Chaos", "Her Mask"]})
    session.expire_all()
    assert scry_diff(new, old) == {"added": ["Burial Chambers: Rain of Chaos"], "removed": ["Burial Chambers: Rebirth and Renewal"]}


def test_csv_round_trip(client, session):
    client.post("/admin/login", data={"password": "test-pass"})
    url = f"/admin/patches/{session.scalar(select(Patch.id).where(Patch.is_current))}/scry.csv"
    text = client.get(url).text
    assert 'Phantasmagoria,yes,"Brush, Paint and Palette; The Mayor"' in text
    client.post(url, files={"file": ("m.csv", "map,cards\nBurial Chambers,The Doctor\nExtra,Rain of Chaos\n")})
    assert {m["name"] for m in client.get("/api/tools/scry").json()["maps"]} == {"Burial Chambers", "Extra"}
    assert client.post(url, files={"file": ("m.csv", "x\n1\n")}).status_code == 400


def test_admin_needs_login(client):
    assert client.get("/admin/patches/1/scry", follow_redirects=False).status_code == 303
