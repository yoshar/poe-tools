"""Best map to scry: which map's own divination cards are worth the most.

A Scrying Orb puts one map's cards on another map, so layout doesn't matter: maps are ranked on their cards alone.

    score = sum over the map's own cards of (drop weight x price), shown with the best map at 100

Cards that can drop in every map are left out, because they add the same to each. Every card
listed for a map drops anywhere in it, but cards with the game's boss tag never come out of stacked decks, so there is
no weight data for them. They aren't counted, except the ones given an assumed weight in /admin.

A card that gives a fixed amount of a currency is worth that currency's price times the amount, divided by the stack
size. Its own market price is ignored: hardly anyone trades these cards, they just turn them in.

Drop weights come from wraeclast.cards' stacked deck counts, all leagues added together. Stacked decks flatten the
odds: a card comes out of them in proportion to its drop weight to the power 2/3, so weight = share ^ 1.5. That is
the conversion behind both wraeclast.cards' own weight estimates and the community's older weight sheets. A card whose weight was
changed this league would be badly off that way (Rebirth and Renewal went from common to about the rarity of House of
Mirrors in 3.30), so when the running league clearly disagrees with the older ones, only the running league counts.
"""
import re
from dataclasses import asdict, dataclass, field
from math import sqrt

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..card_art import card_art
from ..config import settings
from ..items import item_view
from ..models import DivCard, DropLeague, ItemPrice, League, Patch
from ..patches import current_patch

DEFAULT_MIN_PRICE = 4.5  # chaos; cheaper cards usually aren't worth picking up
DECK_EXPONENT = 1.5  # stacked deck share -> drop weight, see above
# The community's weight scale is pinned to this card.
ANCHOR, ANCHOR_WEIGHT = "Rain of Chaos", 121400
# A card counts as reweighted when its deck shares differ by this factor and by this many standard errors. Shares also
# drift a few percent between leagues as other cards come and go, which the factor lets through.
CHANGED_FACTOR = 1.25
CHANGED_SIGMA = 4
# Weights for cards stacked decks can't show, used only while there is no data. A patch has its own list once it is edited
# in /admin. Both of these are Yosha's, 2026-12-25: Damnation is the community consensus, Fire Of Unknown Origin an estimate.
DEFAULT_ASSUMED_WEIGHTS = {"Damnation": 1.0, "Fire Of Unknown Origin": 10.0}
# People gamble on cards for these, so the cards sell for more than the reward is worth. They keep their market price.
GAMBLED_REWARDS = {"Mirror of Kalandra", "Mirror Shard"}
FEW_TRADED = 10  # a reward currency with fewer units traded than this gets a warning; the card still counts
FEW_SEEN = 30  # fewer sightings than this leaves the weight off by 25% or more either way


@dataclass
class Weight:
    weight: float
    seen: int  # stacked deck cards behind it
    changed: bool = False  # reweighted this league, so only this league's data is used
    assumed: bool = False  # set by hand, not from data


@dataclass
class CardRow:
    name: str
    status: str  # counted, cheap, no_data, disabled, unpriced, weak (left out on request)
    price: float | None
    weight: float | None
    value: float = 0.0
    share: float = 0.0
    warnings: list[str] = field(default_factory=list)
    changed: bool = False
    assumed: bool = False
    derived: str | None = None  # how the price follows from the reward, e.g. "5x Divine Orb for 1 card"
    market_price: float | None = None  # what the card itself trades for, when the price is derived
    item: dict = field(default_factory=dict)


@dataclass
class MapRow:
    name: str
    raw_score: float
    score: float
    cards: list[CardRow]
    weak: bool = False


def running_league(leagues: list[DropLeague]) -> DropLeague | None:
    """The league still being played; the most recently updated one between leagues."""
    return max(leagues, key=lambda lg: (not lg.historical, lg.generated_at), default=None)


def combine_weights(leagues: list[DropLeague]) -> dict[str, Weight]:
    """Drop weight of every card, from the stacked deck counts of all leagues added together.

    A league only counts toward cards it has seen, since a card missing from it was disabled or not in the game yet.
    The running league always counts, so a card disabled this league ends up at weight 0.
    """
    now = running_league(leagues)
    if now is None:
        return {}
    old = [lg for lg in leagues if lg is not now]
    shares: dict[str, tuple[float, int, bool]] = {}
    for name in {c for lg in leagues for c in lg.counts}:
        k, n = now.counts.get(name, 0), now.observed_total
        ko = sum(lg.counts.get(name, 0) for lg in old if name in lg.counts)
        no = sum(lg.observed_total for lg in old if name in lg.counts)
        pooled = (k + ko) / (n + no)
        changed = False
        if ko and pooled < 1:
            error = sqrt(pooled * (1 - pooled) * (1 / n + 1 / no))
            ratio = (k / n) / (ko / no)
            changed = abs(k / n - ko / no) > CHANGED_SIGMA * error and not 1 / CHANGED_FACTOR < ratio < CHANGED_FACTOR
        shares[name] = (k / n, k, True) if changed else (pooled, k + ko, False)
    anchor = shares.get(ANCHOR, (0, 0, False))[0]
    if not anchor:
        raise ValueError(f"No {ANCHOR} in the stacked deck data, so weights can't be scaled")
    return {
        name: Weight(ANCHOR_WEIGHT * (share / anchor) ** DECK_EXPONENT, seen, changed)
        for name, (share, seen, changed) in shares.items()
    }


def card_item(name: str, info: DivCard | None, price: ItemPrice | None) -> dict:
    item = item_view(name, "Divination Card", price)
    if info is not None:
        reward = info.reward.split("\n") if info.reward else []
        item["details"] = {"card": {"art": card_art(name), "stack_size": info.stack_size, "reward": reward}}
    return item


def currency_reward(info: DivCard | None, currency: dict[str, ItemPrice]) -> tuple[int, ItemPrice] | None:
    """(amount, currency) when a full stack gives a fixed amount of one priced currency, and nothing else."""
    m = re.fullmatch(r"(?:([\d,]+)x )?([^\n]+)", info.reward) if info is not None else None
    if m is None or not info.stack_size or m[2] in GAMBLED_REWARDS:
        return None
    price = currency.get(m[2])  # random rewards ("5x Currency") aren't the name of any currency
    if price is None or price.chaos_value is None:
        return None
    return int((m[1] or "1").replace(",", "")), price


def currency_warning(orb: ItemPrice) -> str | None:
    """Weak-price warning for a reward. An expensive currency can pass the chaos limit on a handful of trades."""
    if orb.volume_chaos is None:
        return None
    if orb.volume_chaos < settings.low_exchange_volume_chaos:
        return f"Only {orb.volume_chaos:,.0f}c of {orb.name} traded, so its price is unreliable"
    if orb.volume_chaos < FEW_TRADED * orb.chaos_value:
        return f"Fewer than {FEW_TRADED} {orb.name} traded, so its price is unreliable"
    return None


def rate_card(
    name: str, info: DivCard | None, price: ItemPrice | None, weight: Weight | None, min_price: float, skip_weak: bool,
    currency: dict[str, ItemPrice],
) -> CardRow:
    chaos = price.chaos_value if price else None
    row = CardRow(name, "counted", chaos, weight.weight if weight else None, item=card_item(name, info, price))
    reward = currency_reward(info, currency)
    if reward is not None:
        amount, orb = reward
        row.market_price = chaos
        row.price = chaos = amount * orb.chaos_value / info.stack_size
        row.derived = f"{amount}x {orb.name} for {info.stack_size} card{'s' if info.stack_size > 1 else ''}"
    if (info is not None and info.disabled) or (weight is not None and not weight.weight):
        row.status = "disabled"
        return row
    if weight is None:
        row.status = "no_data"
        return row
    row.changed, row.assumed = weight.changed, weight.assumed
    if chaos is None:
        row.status = "unpriced"
        return row
    if chaos < min_price:
        row.status = "cheap"
        return row
    if reward is not None:
        thin = False
        warning = currency_warning(orb)
        if warning:
            row.warnings.append(warning)
    else:
        thin = price.volume_chaos is not None and price.volume_chaos < settings.low_card_volume_chaos
    if thin:
        row.warnings.append(f"Only {price.volume_chaos:,.0f}c traded, so this price is unreliable")
    if weight.seen < FEW_SEEN and not weight.assumed:
        row.warnings.append(f"Only seen {weight.seen} times in stacked decks, so its drop weight is rough")
    if thin and skip_weak:
        row.status = "weak"
        return row
    row.value = weight.weight * chaos
    return row


def rank_maps(maps: list[tuple[str, list[CardRow]]]) -> list[MapRow]:
    """Best first. Card rows are per map, so their share of the map's value can be filled in."""
    out = []
    for name, cards in maps:
        total = sum(c.value for c in cards)
        for c in cards:
            c.share = c.value / total if total else 0.0
        cards.sort(key=lambda c: (-c.value, -(c.price or 0), c.name))
        # A warning matters for the map when the cards it is on carry a good part of the score.
        weak = sum(c.share for c in cards if c.warnings) >= 0.25
        out.append(MapRow(name, total, 0.0, cards, weak))
    best = max((m.raw_score for m in out), default=0)
    for m in out:
        m.score = 100 * m.raw_score / best if best else 0.0
    out.sort(key=lambda m: (-m.raw_score, m.name))
    return out


def assumed_weights(patch: Patch | None) -> dict[str, float]:
    return patch.assumed_weights if patch is not None and patch.assumed_weights is not None else DEFAULT_ASSUMED_WEIGHTS


def cards_without_data(session: Session, patch: Patch, league: League | None) -> list[dict]:
    """For /admin: the scryable maps' cards that have no weight data, plus every card with an assumed weight."""
    measured = combine_weights(list(session.scalars(select(DropLeague))))
    assumed = assumed_weights(patch)
    maps: dict[str, list[str]] = {name: [] for name in assumed}
    for m in patch.scry_maps:
        if m.scryable and not m.removed:
            for c in m.cards:
                if c in assumed or (measured and c not in measured):
                    maps.setdefault(c, []).append(m.name)
    prices = {}
    if league is not None:
        cards = select(ItemPrice).where(ItemPrice.league_id == league.id, ItemPrice.category == "DivinationCard")
        prices = {p.name: p.chaos_value for p in session.scalars(cards)}
    rows = [{"name": n, "maps": where, "price": prices.get(n), "weight": assumed.get(n), "measured": n in measured}
            for n, where in maps.items()]
    return sorted(rows, key=lambda r: (r["weight"] is None, -(r["price"] or 0), r["name"]))


def evaluate_for_league(
    session: Session, league: League, min_price: float = DEFAULT_MIN_PRICE, skip_weak: bool = True
) -> dict:
    patch = current_patch(session)

    def by_name(category: str) -> dict[str, ItemPrice]:
        rows = session.scalars(select(ItemPrice).where(ItemPrice.league_id == league.id, ItemPrice.category == category))
        return {p.name: p for p in rows}

    prices, currency = by_name("DivinationCard"), by_name("Currency")
    leagues = list(session.scalars(select(DropLeague).order_by(DropLeague.generated_at)))
    weights = combine_weights(leagues)
    if weights:
        for name, w in assumed_weights(patch).items():
            weights.setdefault(name, Weight(w, 0, assumed=True))
    infos = {c.name: c for c in session.scalars(select(DivCard))}
    maps = []
    for m in patch.scry_maps if patch else []:
        if m.scryable and not m.removed:
            cards = [
                rate_card(c, infos.get(c), prices.get(c), weights.get(c), min_price, skip_weak, currency) for c in m.cards
            ]
            maps.append((m.name, cards))
    now = running_league(leagues)
    return {
        "league": league.name,
        "chaos_per_divine": league.chaos_per_divine,
        "prices_updated_at": league.prices_updated_at.isoformat() if league.prices_updated_at else None,
        "min_price": min_price,
        "weights": {
            "ready": bool(weights),
            "cards_seen": sum(lg.observed_total for lg in leagues),
            "leagues": [lg.name for lg in leagues],
            "running_league": now.name if now else None,
        },
        "maps": [asdict(m) for m in rank_maps(maps)] if weights else [],
    }
