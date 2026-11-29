"""Shared item display data for every tool: icon, wiki link and tooltip details.

Tools turn an ItemPrice row (or just a name) into `item_view(...)` and hand it to the page. In the browser,
`Items.link(item)` (static/items.js) or the `item_link` Jinja macro (templates/_items.html) renders it with the
PoE-style hover tooltip.
"""
from urllib.parse import quote

from .config import settings
from .models import ItemPrice


def wiki_url(name: str) -> str:
    return "https://www.poewiki.net/wiki/" + quote(name.replace(" ", "_"), safe="_'")


def item_view(name: str, base_type: str | None = None, row: ItemPrice | None = None) -> dict:
    """Everything a page needs to show an item. `row` supplies the icon and mods when poe.ninja has them."""
    return {
        "name": name,
        "base_type": base_type or (row.base_type if row else None) or "",
        "icon": row.icon if row else None,
        "wiki_url": wiki_url(name),
        "details": row.details if row else None,
    }


def price_warnings(chaos: float | None, listings: int | None) -> list[str]:
    """Weak-price warnings, following poe.ninja: few listings, or a price at the floor."""
    w = []
    if listings is not None and listings < settings.low_listing_threshold:
        w.append(f"Only {listings} listings, so this price is unreliable")
    if chaos is not None and chaos <= settings.price_floor_chaos:
        w.append("At poe.ninja's price floor, so it may not actually sell")
    return w
