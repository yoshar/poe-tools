"""Kingsmarch shipping: which port to ship to, and what each port and each resource gets you.

Mechanics (PoE Wiki, Kingsmarch page):

* Kalguuran ports (Riben Fell, Pondium, Kalguur) give runegrafts; Karui ports (Ngakanu, Te Onui, Moti Aro) give
  tattoos. Each port has its own pool (`KingsmarchReward`, game data maintained per patch).
* How many you get depends only on the shipment's raw value (dust and port-quota bonuses don't count): about one
  runegraft per 400k value, capped at 100, or one tattoo per 100k value, capped at 40. Which crops and ores make up
  that value doesn't matter for these rewards.
* Crops decide the gear rewards (different per port), ores and bars decide currency (same at every port).
* Kalguur and Moti Aro keep at least 10% risk even with a full rank 5 crew; the other ports can reach 0%.

Prices are poe.ninja's Tattoo and Runegraft exchange overviews.
"""
import random
import statistics
from dataclasses import asdict, dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..items import item_view
from ..models import ItemPrice, KingsmarchReward, League, Patch
from ..ninja import UNIQUE_CATEGORIES
from .t0 import is_plain

MIN_SHIPMENT = 50_000
MAX_SHIPMENT = 50_000_000
DEFAULT_SHIPMENT = 4_000_000

# Losses when a risk event hits (whole-shipment outcomes on the wiki): pirates, green light, tax, customs,
# raiders, misplaced.
RISK_LOSSES = [1.0, 1.0, 0.75, 0.5, 0.5, 0.25]
AVG_RISK_LOSS = sum(RISK_LOSSES) / len(RISK_LOSSES)
SIMULATIONS = 2000


@dataclass(frozen=True)
class RewardKind:
    name: str  # "Runegraft" / "Tattoo"
    category: str  # poe.ninja exchange type
    value_per_drop: int
    cap: int


RUNEGRAFT = RewardKind("Runegraft", "Runegraft", 400_000, 100)
TATTOO = RewardKind("Tattoo", "Tattoo", 100_000, 40)


@dataclass(frozen=True)
class Port:
    name: str
    group: str  # "Kalguuran" / "Karui"
    kind: RewardKind
    attribute: str
    min_risk: float


PORTS = [
    Port("Riben Fell", "Kalguuran", RUNEGRAFT, "Dexterity", 0.0),
    Port("Pondium", "Kalguuran", RUNEGRAFT, "Intelligence", 0.0),
    Port("Kalguur", "Kalguuran", RUNEGRAFT, "Strength", 0.10),
    Port("Ngakanu", "Karui", TATTOO, "Strength", 0.0),
    Port("Te Onui", "Karui", TATTOO, "Dexterity", 0.0),
    Port("Moti Aro", "Karui", TATTOO, "Intelligence", 0.10),
]
PORT_NAMES = [p.name for p in PORTS]

# Uniques for completing a port quota: (name, base type, required level).
QUOTA_UNIQUES = {
    "Kalguuran": [("Ynda's Stand", "Studded Belt", 52), ("Cadigan's Authority", "Platinum Sceptre", 62)],
    "Karui": [("Kaom's Command", "Siege Helmet", 52), ("Tawhoa's Felling", "Piledriver", 61)],
}

# Crops: (name, shipment value per unit, gear reward per port). Wiki table of rewards.
CROPS = [
    ("Wheat", 12, {"Riben Fell": "Staves, Warstaves", "Ngakanu": "Strength body armours", "Pondium": "Wands",
                   "Te Onui": "Dexterity body armours", "Kalguur": "Sceptres", "Moti Aro": "Intelligence body armours"}),
    ("Corn", 15, {"Riben Fell": "Claws", "Ngakanu": "Strength helmets", "Pondium": "Daggers",
                  "Te Onui": "Dexterity helmets", "Kalguur": "Bows, Quivers", "Moti Aro": "Intelligence helmets"}),
    ("Pumpkin", 18, {"Riben Fell": "Swords", "Ngakanu": "Strength boots", "Pondium": "Maces",
                     "Te Onui": "Dexterity boots", "Kalguur": "Axes", "Moti Aro": "Intelligence boots"}),
    ("Orgourd", 21, {"Riben Fell": "Ward boots", "Ngakanu": "Strength gloves", "Pondium": "Ward gloves",
                     "Te Onui": "Dexterity gloves", "Kalguur": "Ward helmets", "Moti Aro": "Intelligence gloves"}),
    ("Blue Zanthimum", 24, {"Riben Fell": "Rings", "Ngakanu": "Strength shields", "Pondium": "Belts",
                            "Te Onui": "Dexterity shields", "Kalguur": "Amulets", "Moti Aro": "Intelligence shields"}),
]
# Ores: (name, ore value, bar value). Ore smelts 1:1 into a bar.
ORES = [
    ("Crimson Iron", 4, 16),
    ("Orichalcum", 5, 22),
    ("Petrified Amber", 7, 30),
    ("Bismuth", 12, 50),
    ("Verisium", 22, 90),
]


@dataclass
class PoolItem:
    name: str
    weight: float
    chance: float  # per drop
    chaos: float | None
    ev_share: float  # share of the port's expected value
    volume_chaos: float | None
    effect: str
    note: str
    warnings: list[str] = field(default_factory=list)
    item: dict = field(default_factory=dict)


@dataclass
class PortResult:
    name: str
    group: str
    reward: str
    attribute: str
    min_risk: float
    value_per_drop: int
    cap: int
    cap_value: int
    drops: float  # expected drops at the chosen shipment value
    ev_per_drop: float
    ev_per_drop_without_top: float
    ev_shipment: float  # after risk
    ev_shipment_from_top: float  # the part of ev_shipment that comes from the top item
    ev_per_million: float  # after risk, below the cap
    typical: float  # median simulated shipment
    low: float  # 10th percentile
    high: float  # 90th percentile
    top: dict | None
    weak_share: float
    pool: list[PoolItem]
    gear: list[dict]
    quota_uniques: list[dict]
    missing: list[str] = field(default_factory=list)


@dataclass
class KingsmarchResult:
    league: str
    chaos_per_divine: float | None
    prices_updated_at: str | None
    shipment_value: int
    min_shipment: int
    max_shipment: int
    best_port: str | None
    ports: list[PortResult]
    crops: list[dict]
    ores: list[dict]

    def to_dict(self) -> dict:
        return asdict(self)


def exchange_warnings(chaos: float | None, volume: float | None) -> list[str]:
    if chaos is None:
        return ["No poe.ninja price in this league, so it counts as 0"]
    if volume is not None and volume < settings.low_exchange_volume_chaos:
        return [f"Only {volume:,.0f}c traded per day, so this price is unreliable"]
    return []


def expected_drops(value: float, kind: RewardKind) -> float:
    """Drops scale linearly with raw shipment value up to the cap."""
    return min(float(kind.cap), value / kind.value_per_drop)


def _simulate(prices: list[float], weights: list[float], drops: float, risk: float, rng: random.Random) -> list[float]:
    """Shipment values (chaos) over many simulated shipments: whole drops plus a chance at one more, then risk."""
    whole = int(drops)
    frac = drops - whole
    out = []
    for _ in range(SIMULATIONS):
        n = whole + (1 if frac and rng.random() < frac else 0)
        total = sum(rng.choices(prices, weights, k=n)) if n else 0.0
        if risk and rng.random() < risk:
            total *= 1 - rng.choice(RISK_LOSSES)
        out.append(total)
    return out


def _quantile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    i = min(len(sorted_vals) - 1, max(0, round(q * (len(sorted_vals) - 1))))
    return sorted_vals[i]


def evaluate_port(
    port: Port,
    rewards: list[KingsmarchReward],
    prices: dict[str, ItemPrice],
    uniques: dict[str, ItemPrice],
    shipment_value: int,
    seed: int = 1,
) -> PortResult:
    """Pure: the value of one port's pool at a given shipment size."""
    total_w = sum(r.weight for r in rewards if r.weight > 0)
    pool: list[PoolItem] = []
    for r in rewards:
        if r.weight <= 0:
            continue
        row = prices.get(r.name)
        chaos = row.chaos_value if row else None
        details = {"explicit": r.effect.split("\n")} if r.effect else None
        view = item_view(r.name, port.kind.name, row)
        if details:
            view["details"] = details
        pool.append(
            PoolItem(
                name=r.name,
                weight=r.weight,
                chance=r.weight / total_w,
                chaos=chaos,
                ev_share=0.0,
                volume_chaos=row.volume_chaos if row else None,
                effect=r.effect,
                note=r.note,
                warnings=exchange_warnings(chaos, row.volume_chaos if row else None),
                item=view,
            )
        )
    ev = sum(p.chance * (p.chaos or 0) for p in pool)
    for p in pool:
        p.ev_share = p.chance * (p.chaos or 0) / ev if ev else 0.0
    pool.sort(key=lambda p: -(p.chance * (p.chaos or 0)))

    priced = [p for p in pool if p.chaos is not None]
    top = max(priced, key=lambda p: p.chaos, default=None)
    drops = expected_drops(shipment_value, port.kind)
    keep = 1 - port.min_risk * AVG_RISK_LOSS
    top_part = top.chance * top.chaos if top else 0.0

    rng = random.Random(f"{port.name}|{shipment_value}|{seed}")
    sims = sorted(_simulate([p.chaos or 0 for p in pool], [p.weight for p in pool], drops, port.min_risk, rng)) if pool else []

    top_info = None
    if top:
        top_info = {
            "name": top.name,
            "chaos": top.chaos,
            "chance": top.chance,
            # Chance of at least one in a shipment of `drops` (fractional drops count as a partial draw).
            "chance_in_shipment": 1 - (1 - top.chance) ** drops,
            "item": top.item,
            "warnings": top.warnings,
        }
    quota = []
    for name, base, level in QUOTA_UNIQUES[port.group]:
        row = uniques.get(name)
        chaos = row.chaos_value if row else None
        quota.append(
            {
                "name": name,
                "base_type": base,
                "level": level,
                "chaos": chaos,
                "item": item_view(name, base, row),
                "warnings": [] if row else ["No poe.ninja price in this league"],
            }
        )
    return PortResult(
        name=port.name,
        group=port.group,
        reward=port.kind.name,
        attribute=port.attribute,
        min_risk=port.min_risk,
        value_per_drop=port.kind.value_per_drop,
        cap=port.kind.cap,
        cap_value=port.kind.cap * port.kind.value_per_drop,
        drops=drops,
        ev_per_drop=ev,
        ev_per_drop_without_top=ev - top_part,
        ev_shipment=drops * ev * keep,
        ev_shipment_from_top=drops * top_part * keep,
        ev_per_million=1_000_000 / port.kind.value_per_drop * ev * keep,
        typical=statistics.median(sims) if sims else 0.0,
        low=_quantile(sims, 0.10),
        high=_quantile(sims, 0.90),
        top=top_info,
        weak_share=sum(p.ev_share for p in pool if p.warnings),
        pool=pool,
        gear=[{"crop": c, "value": v, "reward": rewards_by_port[port.name]} for c, v, rewards_by_port in CROPS],
        quota_uniques=quota,
        missing=[p.name for p in pool if p.chaos is None],
    )


def _unique_prices(session: Session, league_id: str) -> dict[str, ItemPrice]:
    names = [n for group in QUOTA_UNIQUES.values() for n, _, _ in group]
    best: dict[str, ItemPrice] = {}
    for r in session.scalars(
        select(ItemPrice).where(
            ItemPrice.league_id == league_id,
            ItemPrice.category.in_(UNIQUE_CATEGORIES),
            ItemPrice.name.in_(names),
        )
    ):
        if r.chaos_value is None or not is_plain(r):
            continue
        cur = best.get(r.name)
        if cur is None or (r.listing_count or 0) > (cur.listing_count or 0):
            best[r.name] = r
    return best


def evaluate_for_league(session: Session, league_id: str, shipment_value: int = DEFAULT_SHIPMENT) -> KingsmarchResult | None:
    league = session.get(League, league_id)
    if league is None:
        return None
    patch = session.scalar(select(Patch).where(Patch.is_current))
    rewards = list(patch.kingsmarch_rewards) if patch else []
    prices = {
        r.name: r
        for r in session.scalars(
            select(ItemPrice).where(
                ItemPrice.league_id == league_id, ItemPrice.category.in_([RUNEGRAFT.category, TATTOO.category])
            )
        )
    }
    uniques = _unique_prices(session, league_id)
    ports = [
        evaluate_port(p, [r for r in rewards if r.port == p.name], prices, uniques, shipment_value) for p in PORTS
    ]
    best = max((p for p in ports if p.ev_shipment > 0), key=lambda p: p.ev_shipment, default=None)
    return KingsmarchResult(
        league=league.id,
        chaos_per_divine=league.chaos_per_divine,
        prices_updated_at=league.prices_updated_at.isoformat() if league.prices_updated_at else None,
        shipment_value=shipment_value,
        min_shipment=MIN_SHIPMENT,
        max_shipment=MAX_SHIPMENT,
        best_port=best.name if best else None,
        ports=ports,
        crops=[{"name": c, "value": v, "rewards": r} for c, v, r in CROPS],
        ores=[{"name": n, "ore_value": o, "bar_value": b, "bar_ratio": b / o} for n, o, b in ORES],
    )
