"""T0 uniques: every unique currently worth at least a cutoff (in divines), with its price.

"T0" here means price, not a hand-kept list: any plain unique whose poe.ninja price is at or above the cutoff
(default 50 div, `T0_MIN_DIVINES`; the page can change it). That keeps the list right every league with no
upkeep. Only plain copies count: no Foulborn, corrupted, linked (5L/6L) or special-frame (foil) lines. Items
with variants (Mageblood's flask count, Voices' passives) are one row per variant.
"""
from dataclasses import asdict, dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..items import item_view, price_warnings
from ..models import ItemPrice, League
from ..ninja import UNIQUE_CATEGORIES

CATEGORY_LABELS = {
    "UniqueWeapon": "Weapon",
    "UniqueArmour": "Armour",
    "UniqueAccessory": "Accessory",
    "UniqueFlask": "Flask",
    "UniqueJewel": "Jewel",
}
NORMAL_UNIQUE = 3  # poe.ninja itemClass for an ordinary unique


@dataclass
class UniqueRow:
    name: str
    base_type: str
    variant: str | None
    category: str
    chaos: float
    divines: float
    listing_count: int | None
    warnings: list[str] = field(default_factory=list)
    item: dict = field(default_factory=dict)


@dataclass
class T0List:
    league: str
    min_divines: float
    chaos_per_divine: float | None
    prices_updated_at: str | None
    uniques: list[UniqueRow]
    weak_count: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


def is_plain(r: ItemPrice) -> bool:
    return (
        not r.corrupted
        and not r.links
        and not r.name.startswith("Foulborn ")
        and (r.item_class is None or r.item_class == NORMAL_UNIQUE)
    )


def build_list(rows: list[ItemPrice], chaos_per_divine: float, min_divines: float) -> list[UniqueRow]:
    """Pure filter + sort: plain uniques worth at least `min_divines`, most expensive first."""
    # If poe.ninja lists the same plain item twice, keep the line with the most listings.
    best: dict[tuple, ItemPrice] = {}
    for r in rows:
        if r.chaos_value is None or not is_plain(r):
            continue
        key = (r.name, r.base_type, r.variant)
        cur = best.get(key)
        if cur is None or (r.listing_count or 0) > (cur.listing_count or 0):
            best[key] = r
    out = []
    for r in best.values():
        divines = r.chaos_value / chaos_per_divine
        if divines < min_divines:
            continue
        out.append(
            UniqueRow(
                name=r.name,
                base_type=r.base_type or "",
                variant=r.variant,
                category=CATEGORY_LABELS.get(r.category, r.category),
                chaos=r.chaos_value,
                divines=divines,
                listing_count=r.listing_count,
                warnings=price_warnings(r.chaos_value, r.listing_count),
                item=item_view(r.name, r.base_type, r),
            )
        )
    out.sort(key=lambda u: -u.chaos)
    return out


def list_for_league(session: Session, league_id: str, min_divines: float) -> T0List | None:
    league = session.get(League, league_id)
    if league is None:
        return None
    result = T0List(
        league=league.id,
        min_divines=min_divines,
        chaos_per_divine=league.chaos_per_divine,
        prices_updated_at=league.prices_updated_at.isoformat() if league.prices_updated_at else None,
        uniques=[],
    )
    if not league.chaos_per_divine:
        return result  # can't apply a divine cutoff without the rate
    rows = list(
        session.scalars(
            select(ItemPrice).where(ItemPrice.league_id == league_id, ItemPrice.category.in_(UNIQUE_CATEGORIES))
        )
    )
    result.uniques = build_list(rows, league.chaos_per_divine, min_divines)
    result.weak_count = sum(1 for u in result.uniques if u.warnings)
    return result
