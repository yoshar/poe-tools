"""Gem corruption: odds, prices, and the page."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.ingest import run_fetch
from app.models import Patch, PriceHistory
from app.patches import copy_patch
from app.seed import seed_if_empty
from app.tools.gems import DEFAULT_RULES, State, corrupt, gem_data
from app.update_gem_data import extract, quality_text


def roll(state=State(20, 20), max_level=20, has_vaal=True, quality_matters=True, rules=DEFAULT_RULES):
    out = corrupt(state, max_level, has_vaal, quality_matters, rules)
    assert sum(out.values()) == pytest.approx(1)
    return out


def test_one_corruption_of_a_20_20_gem():
    out = roll()
    assert out[State(20, 20)] == pytest.approx(0.25)  # nothing; quality always moves by at least 1
    assert out[State(21, 20)] == out[State(19, 20)] == pytest.approx(0.125)
    assert out[State(20, 20, True)] == pytest.approx(0.25)
    assert out[State(20, 23)] == pytest.approx(0.25 * 8 / 20)  # +3 to +10 all stop at 23%
    assert out[State(20, 21)] == out[State(20, 10)] == pytest.approx(0.25 / 20)


def test_overlapping_results_are_merged():
    assert roll(has_vaal=False)[State(20, 20)] == pytest.approx(0.5)
    empower = roll(State(3, 0), max_level=3, has_vaal=False, quality_matters=False)
    assert empower == pytest.approx({State(3, 0): 0.75, State(4, 0): 0.125, State(2, 0): 0.125})


def test_caps_hold_on_a_second_corruption():
    out = roll(State(21, 23))
    assert max(s.level for s in out) == 21 and max(s.quality for s in out) == 23
    assert out[State(21, 23)] == pytest.approx(0.25 + 0.125 + 0.25 * 10 / 20)  # nothing, blocked +1, blocked quality gain
    assert roll(State(20, 20, True))[State(20, 20, True)] == pytest.approx(0.5)  # already the Vaal version


def test_the_lens_destroys_instead_of_doing_nothing():
    out = corrupt(State(21, 20), 20, False, True, DEFAULT_RULES, lens=True)
    assert out[None] == pytest.approx(0.25) and sum(out.values()) == pytest.approx(1)
    assert out[State(21, 23)] == pytest.approx(0.25 * 8 / 21)
    assert out[State(20, 20)] == pytest.approx(0.125)
    assert out[State(21, 20)] == pytest.approx(0.125 + 0.25 + 0.25 / 21)  # +1 blocked, no Vaal version, 0 quality


@pytest.fixture
def client(session, ninja_client):
    seed_if_empty(session)
    log = run_fetch(session, ninja_client)
    assert log.ok, log.message
    from app.main import app

    with TestClient(app) as tc:
        yield tc


def gem(client, name, **params):
    return client.get("/api/tools/gem-corruption/gem", params={"name": name, **params}).json()["gem"]


def pick(outcomes, level, quality="Any", name=None):
    return next(o for o in outcomes if (o["level"], o["quality"]) == (level, quality) and name in (None, o["name"]))


def test_single_corruption_profit(client):
    g = gem(client, "Grace")
    assert g["kind"] == "Vaal" and g["input_label"] == "20/20" and g["input_cost"] == 20
    # Worse than 20% quality is priced as 20/0, and 21-22% as 20/20.
    revenue = 0.25 * 16 + 0.125 * 200 + 0.125 * 4 + 0.25 * 40 + 0.25 / 20 * (8 * 60 + 2 * 16 + 10 * 6)
    assert g["single"]["revenue"] == pytest.approx(revenue)
    assert g["single"]["cost"] == 21  # gem + Vaal Orb
    assert g["single"]["profit"] == pytest.approx(revenue - 21)
    assert g["single"]["chance_of_profit"] == pytest.approx(0.125 + 0.25 * 8 / 20 + 0.25)
    assert sum(o["chance"] for o in g["outcomes"]) == pytest.approx(1)
    assert sum(o["chance"] * o["profit"] for o in g["outcomes"]) == pytest.approx(g["single"]["profit"])


def test_exceptional_gems_ignore_quality(client):
    g = gem(client, "Empower Support")
    assert [(o["level"], o["quality"], o["chance"]) for o in g["outcomes"]] == [
        ("4", "Any", 0.125), ("3", "Any", 0.75), ("2", "Any", 0.125)
    ]
    assert [o["level"] for o in g["targets"]] == ["4"]
    assert g["single"]["profit"] == pytest.approx(0.125 * 900 + 0.75 * 80 + 0.125 * 20 - 101)


def test_eclipse_quality_is_only_xp(client):
    # poe.ninja lists it with quality, but every quality of a level is the same gem.
    g = gem(client, "Eclipse Support")
    assert g["kind"] == "XP quality" and not g["gamble"]
    assert [(o["level"], o["chance"], o["chaos"]) for o in g["outcomes"]] == [
        ("4", 0.125, 78000), ("3", 0.75, 6000), ("2", 0.125, None)
    ]
    levels = {r["name"]: r for r in client.get("/api/tools/gem-leveling").json()["gems"]}
    assert levels["Eclipse Support"]["sell"] == 13000


def test_double_corruption(client):
    g = gem(client, "Empower Support", lens_cost=10)
    # Level 4 after the lens: hit it now and keep it, or hit it second.
    l4 = 0.125 * 0.625 + 0.75 * 0.125
    assert pick(g["double_outcomes"], "4")["chance"] == pytest.approx(l4)
    assert g["double_outcomes"][-1]["name"] == "Destroyed" and g["double_outcomes"][-1]["chance"] == pytest.approx(0.25)
    assert sum(o["chance"] for o in g["double_outcomes"]) == pytest.approx(1)
    assert sum(o["chance"] * o["profit"] for o in g["double_outcomes"]) == pytest.approx(g["double"]["profit"])
    gains = {o["level"]: o["lens_gain"] for o in g["outcomes"]}
    assert gains["3"] == pytest.approx(0.125 * 900 + 0.5 * 80 + 0.125 * 20 - 10 - 80)
    # Using the lens only where it pays is never worse than either fixed plan.
    assert g["smart"]["profit"] == pytest.approx(
        g["single"]["profit"] + sum(o["chance"] * max(o["lens_gain"], 0) for o in g["outcomes"])
    )
    assert g["smart"]["profit"] >= max(g["single"]["profit"], g["double"]["profit"])


def test_lens_costs_a_temple(client):
    data = client.get("/api/tools/gem-corruption/gem", params={"name": "Grace"}).json()
    assert data["lens_used"] == 12 and data["gem"]["double"]["cost"] == 20 + 1 + 12


def test_vaal_versions_and_supports(client):
    gems = {g["name"]: g for g in client.get("/api/tools/gem-corruption").json()["gems"]}
    assert gems["Arc of Surging"]["kind"] == gems["Purity of Fire"]["kind"] == "Vaal"
    assert gems["Sacrifice Support"]["kind"] == "Other"  # Vaal Sacrifice is a different support
    assert gems["Vaal Sacrifice Support"]["start_levels"] == [3, 1]
    assert not any(n.startswith("Vaal ") and not n.endswith("Support") for n in gems)
    # No line for a Vaal 20/20 of this one, so it's priced as the plain gem.
    vaal = pick(gem(client, "Arc of Surging")["outcomes"], "20", "20%", "Vaal Arc of Surging")
    assert vaal["chaos"] == 35 and vaal["warnings"]


def test_better_copies_cap_prices(client):
    g = gem(client, "Arc")
    assert pick(g["outcomes"], "20", "20%", "Arc")["chaos"] == 30  # not 50
    levels = {r["name"]: r for r in client.get("/api/tools/gem-leveling").json()["gems"]}
    assert levels["Arc"]["sell"] == 30  # a 20/0 listed at 90 next to a 20/20 at 30
    assert levels["Vaal Sacrifice Support"]["sell"] == 90  # 3/20 less 20 Gemcutter's Prisms


def test_corrupted_gems_never_beat_making_a_clean_one(client):
    # 20/0 at 5c plus 20 prisms (10c) is dearer than the 12c 20/20, so 12c is the cost and the cap.
    g = gem(client, "Faster Attacks Support")
    assert g["input_cost"] == 12
    # Arc costs 30c clean, and your own cheaper gem doesn't lower what a corrupted one sells for.
    assert pick(gem(client, "Arc", gem_cost=1)["outcomes"], "20", "20%", "Arc")["chaos"] == 30


def test_lens_profit_is_flagged_on_its_own(client):
    g = gem(client, "Grace")
    assert not g["unreliable"] and g["lens_unreliable"]  # the 21/23 has only 2 listings
    assert g["lens_weak_share"] > 0.25


def test_targets_name_the_result_level_and_quality(client):
    targets = [(o["name"], o["level"], o["quality"]) for o in gem(client, "Grace")["targets"]]
    assert targets == [("Grace", "21", "20%"), ("Vaal Grace", "20", "20%"), ("Grace", "20", "23%")]
    # The 21/0 sells like the 21/20, so only the level matters.
    assert [(o["level"], o["quality"]) for o in gem(client, "Haste")["targets"]] == [("21", "Any")]


def test_quality_only_gems_start_at_level_1(client):
    g = gem(client, "Convocation")
    assert g["start_level"] == 1 and g["start_levels"] == [20, 1] and g["input_label"] == "1/20"
    assert [(o["level"], o["quality"]) for o in g["targets"]] == [("Any", "23%")]
    assert g["single"]["profit"] == pytest.approx(0.25 * 8 / 20 * 440 - 6)
    high = gem(client, "Convocation", start=20)
    assert high["start_level"] == 20 and high["input_cost"] == 50
    assert [(o["level"], o["quality"]) for o in high["targets"]] == [("Any", "23%")]


def test_your_own_costs(client):
    g = gem(client, "Grace", gem_cost=5, vaal_cost=3)
    assert g["single"]["cost"] == 8 and g["input_label"].endswith("(your price)")
    for bad in ({"vaal_cost": "abc"}, {"lens_cost": "-1"}):
        assert client.get("/api/tools/gem-corruption/gem", params={"name": "Grace", **bad}).status_code == 400
    assert client.get("/api/tools/gem-corruption/gem", params={"name": "Nope"}).status_code == 404


def test_market_and_leveling(client):
    data = client.get("/api/tools/gem-corruption").json()
    gems = {g["name"]: g for g in data["gems"]}
    assert "Vaal Grace" not in gems  # already corrupted
    assert [g["single"]["profit"] for g in data["gems"]] == sorted((g["single"]["profit"] for g in data["gems"]), reverse=True)
    assert gems["Awakened Empower Support"]["gamble"] and gems["Awakened Empower Support"]["unreliable"]
    assert not gems["Empower Support"]["gamble"]
    levels = {r["name"]: r for r in client.get("/api/tools/gem-leveling").json()["gems"]}
    assert levels["Grace"]["profit"] == 9 and not levels["Grace"]["weak"]
    assert levels["Empower Support"]["profit"] == 70 - 10  # less 20 Gemcutter's Prisms
    assert levels["Awakened Empower Support"]["max_level"] == 4 and levels["Awakened Empower Support"]["weak"]


def test_leveling_ranks_by_profit_per_xp(client):
    rows = client.get("/api/tools/gem-leveling").json()["gems"]
    levels = {r["name"]: r for r in rows}
    assert "roi" not in rows[0]
    grace = levels["Grace"]
    assert grace["xp"] == gem_data()["Grace"]["xp"] and not grace["with_quality"]
    assert grace["profit_per_100m"] == pytest.approx(9 / grace["xp"] * 1e8)
    # Quality halves the experience of the exceptional gems, and only those.
    assert levels["Eclipse Support"]["with_quality"] and levels["Eclipse Support"]["xp"] == round(1666045137 / 2)
    assert levels["Greater Spell Echo Support"]["xp"] == 1666045137
    ranks = [r["profit_per_100m"] for r in rows if r["profit_per_100m"] is not None]
    assert ranks == sorted(ranks, reverse=True)
    # One isn't in the game data yet, and the game data has the wrong max level for the other.
    assert {r["name"] for r in rows if r["xp"] is None} == {"Brand New Support", "Lightning Tendrils"}
    assert {r["name"] for r in rows[-2:]} == {"Brand New Support", "Lightning Tendrils"}
    assert levels["Lightning Tendrils"]["max_level"] == 20


def test_weak_markets_are_not_just_rare_gems(client):
    levels = {r["name"]: r for r in client.get("/api/tools/gem-leveling").json()["gems"]}
    generosity = levels["Generosity Support"]  # 105 listings, but only 2 behind the price
    assert generosity["weak"] and not generosity["rare"] and len(generosity["warnings"]) == 2
    echo = levels["Greater Spell Echo Support"]  # few listings, priced every day
    assert echo["rare"] and not echo["weak"]


def test_vendor_gems_and_tooltips(client):
    levels = {r["name"]: r for r in client.get("/api/tools/gem-leveling").json()["gems"]}
    assert levels["Grace"]["vendor"] and levels["Arc"]["vendor"]
    assert not any(levels[n]["vendor"] for n in ("Empower Support", "Greater Spell Echo Support", "Brand New Support"))
    tip = levels["Grace"]["item"]["details"]["gem"]
    assert tip["max_level"] == 20 and ["Reservation", "50% Mana"] in tip["props"]
    assert tip["quality"] == ["40% increased Area of Effect"]
    assert gem(client, "Grace")["item"]["details"]["gem"] == tip
    assert "gem" not in (levels["Brand New Support"]["item"]["details"] or {})


def test_quality_text():
    assert quality_text("{a_+%}% increased Damage", {"a_+%": 500}) == "10% increased Damage"
    assert quality_text("{a}% to Critical Strike Multiplier", {"a": 2000}) == "+40% to Critical Strike Multiplier"
    assert quality_text("Base radius is {r/locations_to_metres} metres", {"r": 150}) == "+0.3 metres to base radius"
    assert quality_text("{a}% increased Duration", {"a": -500}) == "10% reduced Duration"
    assert quality_text("Damage {f}% [DamageFaster|Faster]", {"f": 500}) == "Damage 10% Faster"


def test_gem_data_from_the_game_files():
    def entry(name, top, xp, id_=None, base=None):
        return {"display_name": name, "is_support": False, "static": {}, "per_level": {str(top): {"experience": xp}},
                "base_item": {"id": id_ or name, "display_name": base or name, "max_level": top}}

    quests = {"q": {"reward_offers": {"q": {"quest": {"Smite": {}}, "vendor": {"Arc": {"npc": "Nessa"}}}}}}
    out = extract({
        "Arc": entry("Arc", 20, 300), "ArcRoyale": entry("Arc", 10, 5), "ArcOld": entry("Arc", 1, 0),
        "ArcAltX": entry("Arc of Surging", 20, 300, "Arc", "Arc"), "Portal": entry("Portal", 1, 0),
        "Smite": entry("Smite", 20, 300),
        "Monster": {"display_name": "Monster skill", "base_item": None},
    }, quests)
    assert {n: (g["max_level"], g["xp"], g["vendor"]) for n, g in out.items()} == {
        "Arc": (20, 300, True), "Arc of Surging": (20, 300, False), "Portal": (1, None, False),
        "Smite": (20, 300, True),  # a quest reward, and vendors sell those
    }


def test_rules_are_edited_per_patch(client, session):
    client.post("/admin/login", data={"password": "test-pass"})
    patch = session.scalar(select(Patch).where(Patch.is_current))
    form = {"nothing": 100, "level": 0, "quality": 0, "vaal": 0, "lens_destroy": 50,
            "lens_level": 50, "lens_quality": 0, "lens_vaal": 0, "xp_quality_gems": "Grace\n"}
    r = client.post(f"/admin/patches/{patch.id}/gem-rules", data=form, follow_redirects=False)
    assert r.status_code == 303
    assert gem(client, "Grace")["double_outcomes"][-1]["chance"] == pytest.approx(0.5)
    assert gem(client, "Empower Support")["kind"] == "Other"
    session.expire_all()
    assert copy_patch(session, patch, "Next").gem_rules["lens_destroy"] == 50
    assert client.post(f"/admin/patches/{patch.id}/gem-rules", data={**form, "nothing": 0}).status_code == 400


def test_gem_prices_keep_no_history(client, session):
    n = select(func.count()).select_from(PriceHistory).where(PriceHistory.category == "SkillGem")
    assert session.scalar(n) == 0


def test_page_renders(client):
    r = client.get("/tools/gem-corruption")
    assert r.status_code == 200 and "What to corrupt" in r.text
    r = client.get("/tools/gem-leveling")
    assert r.status_code == 200 and 'id="leveling"' in r.text
    assert 'href="/tools/gem-leveling" class="active" aria-current="page"' in r.text
    assert r.text.count('class="active"') == 1
    home = client.get("/").text
    assert "/tools/gem-corruption" in home and "/tools/gem-leveling" in home and 'class="active"' not in home
