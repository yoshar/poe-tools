"""Reading the PoE Wiki's API, and merging it into a patch without losing hand edits."""
from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import wiki, wiki_sync
from app.models import FetchLog, GarishOutcome, Patch, utcnow
from app.patches import copy_patch
from app.seed import garish_rows, kingsmarch_rows, seed_if_empty, t0_rows
from app.wiki import WikiClient
from app.wiki_sync import is_due, run_sync
from tests.fixtures import wiki as fx


def fake_wiki(pages=None, calls=None):
    def rows(items):
        keys = ("name", "base item", "class id", "tags", "description")
        return {"cargoquery": [{"title": dict(zip(keys, i))} for i in items]}

    def handler(request: httpx.Request) -> httpx.Response:
        p = request.url.params
        if calls is not None:
            calls.append(p)
        assert request.url.path == "/w/api.php" and request.headers["User-Agent"].startswith("poe-tools")
        if p["action"] == "cargoquery":
            where = p["where"]
            return httpx.Response(200, json=rows(
                fx.KINGSMARCH_ITEMS if "Runegraft" in where else fx.JEWELS if "is_drop_restricted" in where else fx.T0_ITEMS
            ))
        text = {**fx.PAGES, **(pages or {})}.get(p["titles"])
        page = {"missing": True} if text is None else {"revisions": [{"slots": {"main": {"content": text}}}]}
        return httpx.Response(200, json={"query": {"pages": [page]}})

    return WikiClient(transport=httpx.MockTransport(handler))


def test_garish_outcomes_are_drop_anywhere_unique_jewels():
    assert wiki.garish_outcomes(fake_wiki()) == {
        "Ancestral Vision": {"base_type": "Viridian Jewel"},
        "Lioneye's Fall": {"base_type": "Viridian Jewel"},
    }


def test_t0_uses_the_newest_version_column():
    calls = []
    found = wiki.t0_uniques(fake_wiki(calls=calls))
    assert found == {
        "Rakiata's Dance": {"base_type": "Engraved Greatsword", "item_class": "Two Hand Sword"},
        "The Sword of Ages": {"base_type": "Exquisite Blade", "item_class": "Two Hand Sword"},
        "Kalandra's Touch": {"base_type": "Ring", "item_class": "Ring"},
        "Reefbane": {"base_type": "Fishing Rod", "item_class": "Fishing Rod"},
    }
    assert "\"Rakiata's Dance\"" in calls[-1]["where"]


def test_kingsmarch_pools_come_from_tags_and_page_weights():
    found = wiki.kingsmarch_rewards(fake_wiki())
    assert found["Riben Fell|Runegraft of Quaffing"] == {
        "weight": 30,
        "effect": "Non-instant Mana Recovery from Flasks is also Recovered as Life\n25% reduced Mana Recovery",
        "note": "",
    }
    assert {k for k in found if "Angler" in k} == {f"{p}|Runegraft of the Angler" for p in ("Riben Fell", "Pondium", "Kalguur")}
    assert found["Pondium|Runegraft of the Angler"]["weight"] == 0.5 and "guess" in found["Pondium|Runegraft of the Angler"]["note"]
    assert found["Moti Aro|Journey Tattoo of the Soul"]["weight"] == 0.1
    assert found["Moti Aro|Tattoo of the Kitava Heart Eater"]["weight"] == 4
    assert found["Ngakanu|Tattoo of the Kitava Rebel"]["effect"] == "10% chance to Avoid Bleeding"
    # Nothing on the wiki yet: kept out of the averages rather than guessed.
    assert found["Pondium|Runegraft of Newness"] == {"weight": 0, "effect": "x", "note": wiki.NO_WEIGHT_NOTE}


def test_long_queries_are_paged():
    def handler(request):
        offset, n = int(request.url.params["offset"]), 500 if request.url.params["offset"] == "0" else 3
        return httpx.Response(200, json={"cargoquery": [{"title": {"name": f"n{offset + i}"}} for i in range(n)]})

    assert len(WikiClient(transport=httpx.MockTransport(handler)).items("x")) == 503


@pytest.mark.parametrize("response,message", [
    (httpx.Response(200, text="<!doctype html>Making sure you're not a bot!"), "bot check"),
    (httpx.Response(403, text="Sorry, you have been blocked"), "firewall"),
    (httpx.Response(200, json={"error": {"info": "bad field"}}), "bad field"),
])
def test_unusable_answers_are_explained(response, message):
    with pytest.raises(wiki.WikiError, match=message):
        WikiClient(transport=httpx.MockTransport(lambda r: response)).page("Tattoo")


def test_checks_compare_numbers_kept_in_the_code():
    rules = wiki_sync.rules_for(None)
    assert wiki.check_kingsmarch(fake_wiki()) == []
    assert wiki.check_gem_odds(fake_wiki(), rules) == []
    changed = fake_wiki({
        "Kingsmarch": fx.KINGSMARCH_PAGE.replace("| Wheat || 12", "| Wheat || 13").replace("cap of 40 tattoos", "limit of 40"),
        "Vaal Orb": "===Gems===\nReworded.",
    })
    assert wiki.check_kingsmarch(changed) == [
        "Most tattoos in a shipment: not found on the Kingsmarch page, which has been reworded. Check it by hand.",
        "Wheat value: the Kingsmarch page says 13, the site uses 12.",
    ]
    assert len(wiki.check_gem_odds(changed, {**rules, "lens_destroy": 50})) == 5


# ------------------------------------------------------------------- merging


def merge_garish(rows, before, now):
    return wiki_sync.merge(rows, before, now, lambda r: r.name, lambda k, f: GarishOutcome(name=k, **f))


def test_merge_applies_wiki_changes_and_keeps_hand_edits():
    before = {n: {"base_type": "Old"} for n in ("Same", "Changed", "Edited", "Gone", "Gone edited", "Deleted by hand")}
    now = {n: {"base_type": "Old"} for n in ("Same", "Deleted by hand")} | {
        "Changed": {"base_type": "New"}, "Edited": {"base_type": "New"}, "Added": {"base_type": "New"}}
    rows = [GarishOutcome(name=n, base_type=b) for n, b in [
        ("Same", "Old"), ("Changed", "Old"), ("Edited", "Mine"), ("Gone", "Old"), ("Gone edited", "Mine"), ("By hand", "Mine")]]
    done = merge_garish(rows, before, now)
    assert {r.name: r.base_type for r in rows} == {
        "Same": "Old", "Changed": "New", "Edited": "Mine", "Gone edited": "Mine", "By hand": "Mine", "Added": "New"}
    assert done == ["Changed: base_type is now 'New'", "added Added", "removed Gone"]
    assert merge_garish(rows, now, now) == []


def snapshot(rows, key, fields):
    return {key(r): {f: getattr(r, f) for f in fields} for r in rows}


@pytest.fixture
def full_wiki(monkeypatch):
    """The wiki agreeing with the seed, plus The Sword of Ages. Tests change `data` to change the wiki."""
    data = {
        "garish_outcomes": snapshot(garish_rows(), lambda r: r.name, ["base_type"]),
        "t0_uniques": {
            **snapshot(t0_rows(), lambda r: r.name, ["base_type", "item_class"]),
            "The Sword of Ages": {"base_type": "Exquisite Blade", "item_class": "Two Hand Sword"},
        },
        "kingsmarch_rewards": snapshot(kingsmarch_rows(), lambda r: f"{r.port}|{r.name}", ["weight", "effect", "note"]),
    }
    monkeypatch.setattr(wiki_sync, "LISTS", [
        wiki_sync.WikiList(s.label, s.attribute, lambda c, a=s.attribute: data[a], s.key, s.make, s.seeded)
        for s in wiki_sync.LISTS
    ])
    return data


def test_first_sync_adds_what_the_seed_lacks_and_keeps_edits(session, full_wiki):
    seed_if_empty(session)
    patch = session.scalar(select(Patch))
    patch.garish_outcomes.remove(next(o for o in patch.garish_outcomes if o.name == "Firesong"))
    session.commit()
    assert is_due(session)
    entry = run_sync(session, fake_wiki())
    assert entry.ok and not is_due(session)
    assert entry.message.splitlines() == [
        "Garish Power jewels: no changes",
        "T0 uniques: added The Sword of Ages",
        "Kingsmarch pools: no changes",
        "Kingsmarch numbers: match the wiki",
        "Gem corruption odds: match the wiki",
        "Kingsmarch weights: none missing",
    ]
    assert len(patch.garish_outcomes) == 13 and len(patch.t0_uniques) == 19
    assert next(u for u in patch.t0_uniques if u.name == "Varunastra").note  # notes are ours, not the wiki's
    # A new league's patch keeps the memory of what the wiki said, so the removed jewel stays removed there too.
    copy_patch(session, patch, "Next")
    session.commit()
    assert "T0 uniques: no changes" in run_sync(session, fake_wiki()).message
    assert len(session.scalar(select(Patch).where(Patch.is_current)).garish_outcomes) == 13


def test_a_broken_page_changes_nothing_and_is_retried(session, full_wiki):
    seed_if_empty(session)
    full_wiki["garish_outcomes"] = {"Firesong": {"base_type": "Crimson Jewel"}}
    entry = run_sync(session, fake_wiki())
    assert not entry.ok and "Garish Power jewels FAILED: only 1 entries, down from 14" in entry.message
    patch = session.scalar(select(Patch))
    assert len(patch.garish_outcomes) == 14 and len(patch.t0_uniques) == 19  # the other lists still went through
    assert "garish_outcomes" not in patch.wiki_data
    assert is_due(session)


def test_due_again_after_a_week(session):
    session.add(FetchLog(source="wiki", ok=True, started_at=utcnow() - timedelta(days=6)))
    session.commit()
    assert not is_due(session)
    session.query(FetchLog).update({"started_at": utcnow() - timedelta(days=8)})
    session.commit()
    assert is_due(session)


def test_admin_can_sync_now(session, full_wiki, monkeypatch):
    seed_if_empty(session)
    from app.main import app
    from app.routers import admin

    monkeypatch.setattr(admin, "WikiClient", fake_wiki)
    with TestClient(app) as tc:
        assert "/admin/login" in str(tc.post("/admin/wiki-now").url)
        tc.post("/admin/login", data={"password": "test-pass"})
        assert "T0 uniques: added The Sword of Ages" in tc.post("/admin/wiki-now").text
