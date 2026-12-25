"""Kingsmarch shipping: port pools priced from poe.ninja's Tattoo and Runegraft exchange."""
import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.ingest import run_fetch
from app.models import ItemPrice, KingsmarchReward, Patch
from app.patches import copy_patch
from app.seed import KINGSMARCH_REWARDS, seed_if_empty
from app.tools import kingsmarch as km


@pytest.fixture
def client(session, ninja_client):
    seed_if_empty(session)
    run_fetch(session, ninja_client)
    from app.main import app

    with TestClient(app) as tc:
        yield tc


def by_name(data):
    return {p["name"]: p for p in data["ports"]}


def test_seed_pools_match_the_wiki():
    ports = {}
    for port, name, weight, effect, _ in KINGSMARCH_REWARDS:
        ports.setdefault(port, []).append(name)
        assert effect, name
        assert weight > 0
    assert set(ports) == set(km.PORT_NAMES)
    # 8/10/10 port runegrafts plus Fortress, Gemcraft and Angler at every Kalguuran port.
    assert [len(ports[p]) for p in ["Riben Fell", "Pondium", "Kalguur"]] == [11, 13, 13]
    for p in ["Riben Fell", "Pondium", "Kalguur"]:
        assert {"Runegraft of the Fortress", "Runegraft of Gemcraft", "Runegraft of the Angler"} <= set(ports[p])
    assert "Runegraft of the Warp" in ports["Pondium"]
    # Tattoos by attribute, plus that attribute's Journey tattoo.
    assert "Tattoo of the Valako Shieldbearer" in ports["Ngakanu"] and "Journey Tattoo of the Body" in ports["Ngakanu"]
    assert "Journey Tattoo of the Mind" in ports["Te Onui"]
    assert "Tattoo of the Arohongui Shaman" in ports["Moti Aro"]
    assert sum(len(v) for v in ports.values()) == 90


def test_drops_scale_with_value_up_to_the_cap():
    assert km.expected_drops(4_000_000, km.TATTOO) == 40
    assert km.expected_drops(40_000_000, km.TATTOO) == 40
    assert km.expected_drops(1_000_000, km.RUNEGRAFT) == 2.5
    assert km.expected_drops(50_000_000, km.RUNEGRAFT) == 100


def test_port_values_at_4m(client):
    data = client.get("/api/tools/kingsmarch").json()
    assert data["shipment_value"] == 4_000_000 and data["league"] == "Covens"
    ports = by_name(data)
    # Same numbers as the prototype spreadsheet.
    pon = ports["Pondium"]
    assert pon["drops"] == 10
    assert pon["ev_per_drop"] == pytest.approx(500.2, abs=0.5)
    assert pon["top"]["name"] == "Runegraft of the Warp"
    assert pon["top"]["chance"] == pytest.approx(10 / 185.5, rel=1e-3)
    assert pon["ev_shipment"] == pytest.approx(10 * pon["ev_per_drop"])
    moti = ports["Moti Aro"]
    assert moti["drops"] == 40 and moti["min_risk"] == 0.10
    assert moti["ev_per_drop"] == pytest.approx(67.55, abs=0.1)
    assert moti["ev_shipment"] == pytest.approx(40 * moti["ev_per_drop"] * (1 - 0.1 * km.AVG_RISK_LOSS))
    assert moti["top"]["name"] == "Tattoo of the Arohongui Shaman"
    assert ports["Te Onui"]["top"]["name"] == "Journey Tattoo of the Mind"
    assert data["best_port"] == "Pondium"
    # Simulated percentiles are ordered and in the right ballpark.
    for p in data["ports"]:
        assert p["low"] <= p["typical"] <= p["high"]
    # Pool rows carry the shared item view with the effect as tooltip text and a CDN icon.
    warp = next(i for i in pon["pool"] if i["name"] == "Runegraft of the Warp")
    assert warp["item"]["details"]["explicit"][0].startswith("Debuffs on you expire")
    assert warp["item"]["icon"].startswith("https://web.poecdn.com/gen/image/")
    assert sum(i["chance"] for i in pon["pool"]) == pytest.approx(1)
    assert sum(i["ev_share"] for i in pon["pool"]) == pytest.approx(1)
    # Thinly traded prices are flagged.
    angler = next(i for i in pon["pool"] if i["name"] == "Runegraft of the Angler")
    assert angler["warnings"] and angler["note"]
    # Each port lists its crop gear and quota uniques.
    assert {g["crop"]: g["reward"] for g in pon["gear"]}["Wheat"] == "Wands"
    assert [u["name"] for u in ports["Ngakanu"]["quota_uniques"]] == ["Kaom's Command", "Tawhoa's Felling"]


def test_shipment_value_changes_the_answer(client):
    small = by_name(client.get("/api/tools/kingsmarch?value=400000").json())
    assert small["Pondium"]["drops"] == 1 and small["Ngakanu"]["drops"] == 4
    big = by_name(client.get("/api/tools/kingsmarch?value=40,000,000").json())
    assert big["Pondium"]["drops"] == 100 and big["Moti Aro"]["drops"] == 40
    assert client.get("/api/tools/kingsmarch?value=10").status_code == 400
    assert client.get("/api/tools/kingsmarch?value=lots").status_code == 400


def test_missing_price_counts_as_zero(client, session):
    session.query(ItemPrice).filter(ItemPrice.name == "Runegraft of the Warp").delete()
    session.commit()
    data = client.get("/api/tools/kingsmarch").json()
    pon = by_name(data)["Pondium"]
    assert "Runegraft of the Warp" in pon["missing"]
    assert pon["top"]["name"] == "Runegraft of the Fortress"
    assert data["best_port"] != "Pondium"


def test_pools_follow_the_current_patch(client, session):
    covens = session.scalar(select(Patch).where(Patch.is_current))
    new = copy_patch(session, covens, "Mirage")
    assert len(new.kingsmarch_rewards) == len(KINGSMARCH_REWARDS)
    for r in new.kingsmarch_rewards:
        if r.name == "Runegraft of the Warp":
            r.weight = 1
    session.commit()
    pon = by_name(client.get("/api/tools/kingsmarch").json())["Pondium"]
    assert pon["top"]["chance"] == pytest.approx(1 / 176.5, rel=1e-3)


def test_admin_edits_pools(client, session):
    client.post("/admin/login", data={"password": "test-pass"})
    pid = session.scalar(select(Patch.id).where(Patch.is_current))
    warp = session.scalar(select(KingsmarchReward).where(KingsmarchReward.name == "Runegraft of the Warp"))
    r = client.post(f"/admin/patches/{pid}/kingsmarch/{warp.id}", data={"weight": "3", "note": "checked"})
    assert r.status_code == 200
    session.expire_all()
    assert session.get(KingsmarchReward, warp.id).weight == 3
    page = client.get(f"/admin/patches/{pid}").text
    assert "Kingsmarch port pools (90)" in page
    assert client.post(f"/admin/patches/{pid}/kingsmarch", data={"port": "Nowhere", "name": "x", "weight": "1"}).status_code == 400
    csv_text = client.get(f"/admin/patches/{pid}/kingsmarch.csv").text
    assert csv_text.splitlines()[0] == "port,name,weight,effect,note"
    # Round-trip a trimmed CSV: only Pondium's Warp is left.
    trimmed = csv_text.splitlines()[0] + "\nPondium,Runegraft of the Warp,2,Debuffs,\n"
    client.post(
        f"/admin/patches/{pid}/kingsmarch.csv", files={"file": ("k.csv", io.BytesIO(trimmed.encode()), "text/csv")}
    )
    data = client.get("/api/tools/kingsmarch").json()
    assert [i["name"] for i in by_name(data)["Pondium"]["pool"]] == ["Runegraft of the Warp"]
    assert by_name(data)["Ngakanu"]["pool"] == [] and by_name(data)["Ngakanu"]["top"] is None


def test_page_renders(client):
    r = client.get("/tools/kingsmarch?value=40000000")
    assert r.status_code == 200 and "Kingsmarch Shipping" in r.text and "Runegraft of the Warp" in r.text
    assert "40,000,000" in r.text
    assert "/tools/kingsmarch" in client.get("/").text
