"""T0 uniques: the tier 0 (rarest drop tier) uniques and what each costs right now.

The list itself is hand-maintained game data (`T0Unique`, per patch), taken from the PoE Wiki's analysis of
unique item tiers. Prices come from poe.ninja. Only plain copies are priced: no Foulborn, corrupted, linked
(5L/6L) or special-frame (foil) lines. Items with variants (Mageblood's flask count) get one row per variant.
"""
from dataclasses import asdict, dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..items import item_view, price_warnings
from ..models import ItemPrice, League, Patch, T0Unique
from ..ninja import UNIQUE_CATEGORIES

NORMAL_UNIQUE = 3  # poe.ninja itemClass for an ordinary unique


@dataclass
class UniqueRow:
    name: str
    base_type: str
    variant: str | None
    item_class: str
    note: str
    chaos: float | None
    divines: float | None
    listing_count: int | None
    warnings: list[str] = field(default_factory=list)
    item: dict = field(default_factory=dict)


@dataclass
class T0List:
    league: str
    chaos_per_divine: float | None
    prices_updated_at: str | None
    uniques: list[UniqueRow]
    missing: list[str] = field(default_factory=list)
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


def build_list(entries: list[T0Unique], rows: list[ItemPrice], chaos_per_divine: float | None) -> list[UniqueRow]:
    """Pure: one row per plain priced variant of each T0 unique (or one unpriced row), most expensive first."""
    by_name: dict[str, dict[str | None, ItemPrice]] = {}
    for r in rows:
        if r.chaos_value is None or not is_plain(r):
            continue
        variants = by_name.setdefault(r.name, {})
        cur = variants.get(r.variant)
        if cur is None or (r.listing_count or 0) > (cur.listing_count or 0):
            variants[r.variant] = r
    out = []
    for e in entries:
        lines = by_name.get(e.name)
        if not lines:
            out.append(
                UniqueRow(e.name, e.base_type, None, e.item_class, e.note, None, None, None,
                          ["No poe.ninja price in this league"], item_view(e.name, e.base_type))
            )
            continue
        for r in lines.values():
            out.append(
                UniqueRow(
                    name=e.name,
                    base_type=r.base_type or e.base_type,
                    variant=r.variant,
                    item_class=e.item_class,
                    note=e.note,
                    chaos=r.chaos_value,
                    divines=r.chaos_value / chaos_per_divine if chaos_per_divine else None,
                    listing_count=r.listing_count,
                    warnings=price_warnings(r.chaos_value, r.listing_count),
                    item=item_view(e.name, r.base_type or e.base_type, r),
                )
            )
    out.sort(key=lambda u: -(u.chaos if u.chaos is not None else -1))
    return out


def list_for_league(session: Session, league_id: str) -> T0List | None:
    league = session.get(League, league_id)
    if league is None:
        return None
    patch = session.scalar(select(Patch).where(Patch.is_current))
    entries = list(patch.t0_uniques) if patch else []
    rows = list(
        session.scalars(
            select(ItemPrice).where(
                ItemPrice.league_id == league_id,
                ItemPrice.category.in_(UNIQUE_CATEGORIES),
                ItemPrice.name.in_([e.name for e in entries]),
            )
        )
    )
    uniques = build_list(entries, rows, league.chaos_per_divine)
    return T0List(
        league=league.id,
        chaos_per_divine=league.chaos_per_divine,
        prices_updated_at=league.prices_updated_at.isoformat() if league.prices_updated_at else None,
        uniques=uniques,
        missing=[u.name for u in uniques if u.chaos is None],
        weak_count=sum(1 for u in uniques if u.chaos is not None and u.warnings),
    )
