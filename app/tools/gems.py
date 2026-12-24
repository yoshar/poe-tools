"""Gem corruption: is it worth hitting a gem with a Vaal Orb, and then with a Lapidary Lens?

Corruption rules (PoE 3.30), kept per patch in `Patch.gem_rules` and editable in /admin:

* **Vaal Orb** on a gem rolls one of four results: nothing, level +1/-1, quality -10 to +10 points,
  or the Vaal version of the gem (nothing happens if there isn't one).
* **Lapidary Lens** (Doryani's Institute, tier 3) corrupts an already corrupted gem a second time, with
  the same results except that "nothing" is replaced by destroying the gem. One temple does one gem, so a use costs what a temple does.
* A corrupted gem never goes above its maximum level + 1, or above 23% quality.
* The quality of some exceptional support gems only adds experience, so quality results change nothing for them.

Everything except `*_for_league` is pure: prices in, numbers out.
"""
from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..items import item_view, price_warnings
from ..models import ItemPrice, League, Patch

QUALITY_CAP = 23
START_QUALITY = 20  # quality a gem normally has before it's corrupted
QUALITY_ROLL = 10  # a quality result moves it by -10..+10 points, each equally likely
TEMPLE = "Doryani's Institute (Tier 3)"  # poe.ninja's name for a temple with a Lapidary Lens; one gem per temple
# Vaal gems that aren't just "Vaal " + the skill's name.
VAAL_NAMES = {
    "Dominating Blow": "Vaal Domination",
    "Purity of Fire": "Vaal Impurity of Fire",
    "Purity of Ice": "Vaal Impurity of Ice",
    "Purity of Lightning": "Vaal Impurity of Lightning",
}
UNRELIABLE_SHARE = 0.25  # flag a gem when more than this share of its value rests on weak prices

DEFAULT_RULES = {
    # Relative weights of the four Vaal Orb results.
    "nothing": 25,
    "level": 25,
    "quality": 25,
    "vaal": 25,
    # The same for the Lapidary Lens, which destroys the gem instead of doing nothing.
    "lens_destroy": 25,
    "lens_level": 25,
    "lens_quality": 25,
    "lens_vaal": 25,
    "xp_quality_gems": [
        "Empower Support",
        "Enhance Support",
        "Enlighten Support",
        "Eclipse Support",
        "Awakened Empower Support",
        "Awakened Enhance Support",
        "Awakened Enlighten Support",
    ],
}


def rules_for(patch: Patch | None) -> dict:
    return {**DEFAULT_RULES, **((patch.gem_rules if patch else None) or {})}


# ------------------------------------------------------------------ corruption


@dataclass(frozen=True)
class State:
    level: int
    quality: int
    vaal: bool = False


def corrupt(
    s: State, max_level: int, has_vaal: bool, quality_matters: bool, rules: dict, lens: bool = False
) -> dict[State | None, float]:
    """Every result of one corruption and its chance; None is a destroyed gem. Identical results are merged."""
    level, quality, vaal = (rules[("lens_" if lens else "") + k] for k in ("level", "quality", "vaal"))
    other = rules["lens_destroy" if lens else "nothing"]
    total = other + level + quality + vaal
    out: dict[State | None, float] = defaultdict(float)
    out[None if lens else s] += other / total

    half = level / total / 2
    out[State(min(s.level + 1, max_level + 1), s.quality, s.vaal)] += half
    out[State(max(s.level - 1, 1), s.quality, s.vaal)] += half

    if quality_matters:
        each = quality / total / (2 * QUALITY_ROLL + 1)
        for d in range(-QUALITY_ROLL, QUALITY_ROLL + 1):
            out[State(s.level, min(max(s.quality + d, 0), QUALITY_CAP), s.vaal)] += each
    else:
        out[s] += quality / total

    out[State(s.level, s.quality, s.vaal or has_vaal)] += vaal / total
    return {state: p for state, p in out.items() if p > 0}


# --------------------------------------------------------------------- prices


@dataclass
class Price:
    chaos: float | None
    listings: int | None = None
    exact: bool = True  # False: poe.ninja has no line for this result, so a slightly worse gem's price is used
    warnings: list[str] = field(default_factory=list)


NO_PRICE = Price(None, warnings=["No poe.ninja price, counted as 0"])


def _price(row: ItemPrice, exact: bool = True) -> Price:
    return Price(row.chaos_value, row.listing_count, exact, price_warnings(row.chaos_value, row.listing_count))


def _level(r: ItemPrice) -> int:
    return r.gem_level or 1


def _quality(r: ItemPrice) -> int:
    return r.gem_quality or 0


def _is_weak(r: ItemPrice) -> bool:
    return r.listing_count is not None and r.listing_count < settings.low_listing_threshold


def _capped(p: Price, better: list[ItemPrice]) -> Price:
    """Nobody pays more for a gem than for a better copy of it, so well-listed better copies cap the price."""
    caps = [r for r in better if r.chaos_value < p.chaos and not _is_weak(r)]
    return _price(min(caps, key=lambda r: r.chaos_value), exact=False) if caps else p


def price_corrupted(rows: list[ItemPrice], level: int, quality: int, quality_matters: bool = True) -> Price:
    """Price of a corrupted gem: its own poe.ninja line, or the best line that is no better than it.

    A 20/14 gem has no line, but it sells for at least what a corrupted 20/0 does.
    """
    if not quality_matters:  # any copy of the right level will do; the most listed one is the best guide
        same = [r for r in rows if r.corrupted and _level(r) == level]
        return _price(max(same, key=lambda r: r.listing_count or 0)) if same else NO_PRICE
    exact = best = None
    for r in rows:
        if not r.corrupted:
            continue
        if _level(r) == level and _quality(r) == quality:
            exact = r
        elif _level(r) <= level and _quality(r) <= quality and (best is None or r.chaos_value > best.chaos_value):
            best = r
    row = exact or best
    if row is None:
        return NO_PRICE
    # Uncorrupted copies count as better too: they can still be corrupted.
    better = [r for r in rows if r is not row and _level(r) >= level and _quality(r) >= quality]
    return _capped(_price(row, exact=row is exact), better)


# ------------------------------------------------------------------- one gem


@dataclass
class Gem:
    name: str
    rows: list[ItemPrice]
    vaal_rows: list[ItemPrice]
    max_level: int
    quality_matters: bool
    has_vaal: bool = False

    @property
    def gamble(self) -> bool:
        """Awakened exceptional gems: too rare to corrupt often enough for the average to mean much."""
        return self.name.startswith("Awakened ") and not self.quality_matters

    @property
    def kind(self) -> str:
        if not self.quality_matters:
            return "XP quality"
        return "Vaal" if self.has_vaal else "Other"

    def uncorrupted(self, level: int, quality: int) -> ItemPrice | None:
        return next(
            (r for r in self.rows if not r.corrupted and _level(r) == level and _quality(r) == quality), None
        )

    def price(self, s: State) -> Price:
        """What a corrupted copy sells for."""
        plain = price_corrupted(self.rows, s.level, s.quality, self.quality_matters)
        if not s.vaal:
            return plain
        vaal = price_corrupted(self.vaal_rows, s.level, s.quality)
        # Rare Vaal gems have few lines. The Vaal gem still has the normal skill on it, so fall back to that.
        if not vaal.exact or vaal.chaos is None:
            if (plain.chaos or 0) > (vaal.chaos or 0):
                return Price(plain.chaos, plain.listings, False, plain.warnings)
        return vaal


def natural_max_level(rows: list[ItemPrice]) -> int:
    """Highest level without corruption. poe.ninja doesn't say, so it's read off the levels it lists."""
    top = max(max(_level(r) - 1, 1) if r.corrupted else _level(r) for r in rows)
    return 20 if top > 7 else top


def is_vaal_gem(name: str) -> bool:
    """A corrupted Vaal skill, not a support that happens to start with Vaal (Vaal Sacrifice Support)."""
    return name.startswith("Vaal ") and not name.endswith(" Support")


def vaal_name(name: str, known: set[str]) -> str | None:
    """poe.ninja's name for a gem's Vaal version: "Vaal Arc", or "Vaal Arc (Arc of Surging)" when transfigured."""
    if name.endswith(" Support"):
        return None
    plain = VAAL_NAMES.get(name, "Vaal " + name)
    if plain in known:
        return plain
    base = name
    while " of " in base:
        base = base.rsplit(" of ", 1)[0]
        if "Vaal " + base in known:
            return f"Vaal {base} ({name})"
    return None


def group_gems(rows: list[ItemPrice], rules: dict) -> dict[str, Gem]:
    by_name: dict[str, list[ItemPrice]] = defaultdict(list)
    for r in rows:
        if r.chaos_value is not None:
            by_name[r.name].append(r)
    known, xp = set(by_name), set(rules["xp_quality_gems"])
    gems = {}
    for name, lines in by_name.items():
        if is_vaal_gem(name):  # already corrupted, so never an input
            continue
        vaal = vaal_name(name, known)
        gems[name] = Gem(name, lines, by_name.get(vaal, []), natural_max_level(lines), name not in xp, vaal is not None)
    return gems


@dataclass
class Costs:
    vaal_orb: float
    lens: float
    gcp: float | None = None  # Gemcutter's Prism, for gems only sold without quality


def input_price(gem: Gem, costs: Costs) -> tuple[Price, int, str]:
    """The cheapest way to an uncorrupted max-level gem with 20% quality: its price, quality, and how."""
    lv = gem.max_level
    options = []  # (is weak, chaos, listings, quality, label)

    def add(r: ItemPrice, quality: int, label: str, extra: float = 0.0):
        options.append((_is_weak(r), r.chaos_value + extra, r.listing_count, quality, label))

    if not gem.quality_matters:
        for r in gem.rows:
            if not r.corrupted and _level(r) == lv:
                add(r, _quality(r), f"Level {lv}")
    else:
        if r := gem.uncorrupted(lv, START_QUALITY):
            add(r, START_QUALITY, f"{lv}/{START_QUALITY}")
        if costs.gcp is not None and (r := gem.uncorrupted(lv, 0)):
            add(r, START_QUALITY, f"{lv}/0 plus {START_QUALITY} Gemcutter's Prisms", START_QUALITY * costs.gcp)
    if not options:
        return NO_PRICE, START_QUALITY if gem.quality_matters else 0, f"Level {lv}"
    _, chaos, listings, quality, label = min(options, key=lambda o: o[:2])  # well-listed first, then cheapest
    return Price(chaos, listings, warnings=price_warnings(None, listings)), quality, label


@dataclass
class Strategy:
    """Average result of one way of corrupting a gem."""

    cost: float  # average spend per try
    revenue: float
    profit: float
    roi: float | None
    chance_of_profit: float
    # Tries after which there's roughly a 5 in 6 chance of being ahead overall (None if it loses on average).
    tries_to_average_out: int | None


@dataclass
class Outcome:
    label: str
    chance: float
    chaos: float | None
    profit: float
    listings: int | None
    warnings: list[str]
    # First corruption only: average gain from using the lens on this result instead of selling it.
    lens_gain: float | None = None


@dataclass
class GemEvaluation:
    name: str
    kind: str
    gamble: bool
    max_level: int
    input_label: str
    input_cost: float
    input_listings: int | None
    single: Strategy
    double: Strategy  # lens on every result
    smart: Strategy  # lens only on results where it beats selling
    weak_share: float  # share of the single-corruption value that rests on weak or missing prices
    unreliable: bool
    lens_weak_share: float  # the same for the best use of the lens
    lens_unreliable: bool
    warnings: list[str]
    item: dict
    outcomes: list[Outcome] = field(default_factory=list)
    double_outcomes: list[Outcome] = field(default_factory=list)


def _strategy(paths: list[tuple[float, float, float]]) -> Strategy:
    """paths: (chance, cost, revenue) of every way it can go."""
    cost = sum(p * c for p, c, _ in paths)
    revenue = sum(p * r for p, _, r in paths)
    mean = revenue - cost
    var = sum(p * (r - c - mean) ** 2 for p, c, r in paths)
    return Strategy(
        cost=cost,
        revenue=revenue,
        profit=mean,
        roi=mean / cost if cost else None,
        chance_of_profit=sum(p for p, c, r in paths if r > c),
        tries_to_average_out=max(1, round(var / mean**2)) if mean > 0 else None,
    )


def _label(gem: Gem, s: State) -> str:
    """Results a buyer would treat alike share a label, so their chances are added up."""
    if not gem.quality_matters:
        return f"Level {s.level}"
    q = s.quality
    quality = f"{q}%" if q in (START_QUALITY, QUALITY_CAP) else "21-22%" if q > START_QUALITY else "under 20%"
    return f"{'Vaal, level' if s.vaal else 'Level'} {s.level}, {quality} quality"


def _outcomes(gem: Gem, chances: dict[State, float], price, cost: float, lens_gain=None) -> list[Outcome]:
    groups: dict[str, list[tuple[State, float]]] = defaultdict(list)
    for s, p in chances.items():
        groups[_label(gem, s)].append((s, p))
    out = []
    for label, members in groups.items():
        chance = sum(p for _, p in members)
        prices = [price(s) for s, _ in members]
        value = sum(p * (pr.chaos or 0) for (_, p), pr in zip(members, prices)) / chance
        warnings = list(dict.fromkeys(w for pr in prices for w in pr.warnings))
        if any(pr.chaos is not None and not pr.exact for pr in prices):
            warnings.append("No exact poe.ninja price, so this uses the closest gem that is no better")
        listings = [pr.listings for pr in prices if pr.listings is not None]
        out.append(
            Outcome(
                label=label,
                chance=chance,
                chaos=value if any(pr.chaos is not None for pr in prices) else None,
                profit=value - cost,
                listings=min(listings) if listings else None,
                warnings=warnings,
                lens_gain=sum(p * lens_gain(s) for s, p in members) / chance if lens_gain else None,
            )
        )
    out.sort(key=lambda o: -(o.chaos or 0))
    return out


def evaluate(gem: Gem, costs: Costs, rules: dict, gem_cost: float | None = None, detail: bool = False):
    """Average profit of corrupting this gem once and twice, or None when the gem itself has no price."""
    start_price, quality, input_label = input_price(gem, costs)
    market_cost = start_price
    if gem_cost is not None:
        start_price, input_label = Price(gem_cost), input_label + " (your price)"
    if start_price.chaos is None or gem.max_level < 2:
        return None
    base = start_price.chaos + costs.vaal_orb

    prices: dict[State, Price] = {}

    def price(s: State) -> Price:
        if s not in prices:
            p = gem.price(s)
            plain = not s.vaal and s.level <= gem.max_level and s.quality <= max(quality, START_QUALITY)
            if plain and market_cost.chaos is not None and not market_cost.warnings and (p.chaos or 0) > market_cost.chaos:
                # Nobody pays more for this than for a clean gem that's at least as good.
                p = Price(market_cost.chaos, market_cost.listings, exact=False)
            prices[s] = p
        return prices[s]

    def value(s: State | None) -> float:
        return price(s).chaos or 0.0 if s else 0.0

    def roll(s: State, lens: bool = False) -> dict[State | None, float]:
        return corrupt(s, gem.max_level, gem.has_vaal, gem.quality_matters, rules, lens)

    first = roll(State(gem.max_level, quality))
    second = {s: roll(s, lens=True) for s in first}

    def lens_gain(s: State) -> float:
        return sum(p * value(t) for t, p in second[s].items()) - costs.lens - value(s)

    def lens_paths(s: State, chance: float) -> list[tuple[float, float, float]]:
        return [(chance * p, base + costs.lens, value(t)) for t, p in second[s].items()]

    single = [(p, base, value(s)) for s, p in first.items()]
    double = [x for s, p in first.items() for x in lens_paths(s, p)]
    smart = [x for s, p in first.items() for x in (lens_paths(s, p) if lens_gain(s) > 0 else [(p, base, value(s))])]

    revenue = sum(r * p for p, _, r in single)
    weak = {s: value(s) if price(s).warnings else 0.0 for s in first}
    weak_share = sum(p * weak[s] for s, p in first.items()) / revenue if revenue else 1.0
    lens_weak = sum(
        p * (sum(q * value(t) for t, q in second[s].items() if t and price(t).warnings) if lens_gain(s) > 0 else weak[s])
        for s, p in first.items()
    )
    smart_revenue = sum(p * r for p, _, r in smart)
    lens_weak_share = lens_weak / smart_revenue if smart_revenue else 1.0
    row = next((r for r in gem.rows if r.icon), gem.rows[0])
    ev = GemEvaluation(
        name=gem.name,
        kind=gem.kind,
        gamble=gem.gamble,
        max_level=gem.max_level,
        input_label=input_label,
        input_cost=start_price.chaos,
        input_listings=start_price.listings,
        single=_strategy(single),
        double=_strategy(double),
        smart=_strategy(smart),
        weak_share=weak_share,
        unreliable=weak_share > UNRELIABLE_SHARE or bool(start_price.warnings),
        lens_weak_share=lens_weak_share,
        lens_unreliable=lens_weak_share > UNRELIABLE_SHARE or bool(start_price.warnings),
        warnings=start_price.warnings,
        item=item_view(gem.name, "", row),
    )
    if detail:
        ev.outcomes = _outcomes(gem, first, price, base, lens_gain)
        after: dict[State | None, float] = defaultdict(float)
        for s, p in first.items():
            for t, q in second[s].items():
                after[t] += p * q
        destroyed = after.pop(None, 0.0)
        ev.double_outcomes = _outcomes(gem, after, price, base + costs.lens)
        if destroyed:
            ev.double_outcomes.append(Outcome("Destroyed", destroyed, 0.0, -(base + costs.lens), None, []))
    return ev


# ------------------------------------------------------------------- leveling


@dataclass
class LevelingRow:
    name: str
    max_level: int
    buy: float
    sell: float
    profit: float
    buy_listings: int | None
    sell_listings: int | None
    unreliable: bool
    warnings: list[str]
    item: dict


def leveling(gems: dict[str, Gem], gcp: float | None) -> list[LevelingRow]:
    """Level 1 against max level, both uncorrupted and without quality, biggest gain first."""
    out = []
    for gem in gems.values():
        lv = gem.max_level
        buy, top = gem.uncorrupted(1, 0), gem.uncorrupted(lv, 0)
        if buy is None or lv < 2:
            continue
        if top is not None:
            sell = _capped(_price(top), [r for r in gem.rows if not r.corrupted and _level(r) >= lv and r is not top])
        elif not gem.quality_matters and (top := gem.uncorrupted(lv, START_QUALITY)):
            sell = _price(top)  # quality adds nothing a buyer would pay for
        elif gcp is not None and (top := gem.uncorrupted(lv, START_QUALITY)):
            # Most exceptional gems are only listed with quality, so take off what adding it costs.
            sell = _price(top)
            sell.chaos = max(sell.chaos - START_QUALITY * gcp, 0.0)
        else:
            continue
        # A 1c level 1 gem is normal, so only the listing count matters on the buying side.
        warnings = [f"Level 1: {w}" for w in price_warnings(None, buy.listing_count)] + [
            f"Level {lv}: {w}" for w in sell.warnings
        ]
        out.append(
            LevelingRow(
                name=gem.name,
                max_level=lv,
                buy=buy.chaos_value,
                sell=sell.chaos,
                profit=sell.chaos - buy.chaos_value,
                buy_listings=buy.listing_count,
                sell_listings=sell.listings,
                unreliable=bool(warnings),
                warnings=warnings,
                item=item_view(gem.name, "", top),
            )
        )
    out.sort(key=lambda r: -r.profit)
    return out


# -------------------------------------------------------------------- database


def _load(session: Session, league: League):
    rules = rules_for(session.scalar(select(Patch).where(Patch.is_current)))
    rows = session.scalars(
        select(ItemPrice).where(ItemPrice.league_id == league.id, ItemPrice.category == "SkillGem")
    )
    currency = dict(
        session.execute(
            select(ItemPrice.name, ItemPrice.chaos_value).where(
                ItemPrice.league_id == league.id,
                ItemPrice.category.in_(["Currency", "IncursionTemple"]),
                ItemPrice.name.in_(["Vaal Orb", "Gemcutter's Prism", TEMPLE]),
            )
        ).all()
    )
    return rules, group_gems(list(rows), rules), currency


def _costs(currency: dict, vaal_cost: float | None, lens_cost: float | None) -> Costs:
    vaal = vaal_cost if vaal_cost is not None else currency.get("Vaal Orb")
    lens = lens_cost if lens_cost is not None else currency.get(TEMPLE)
    return Costs(vaal or 0.0, lens or 0.0, currency.get("Gemcutter's Prism"))


def _context(league: League, costs: Costs, currency: dict) -> dict:
    return {
        "league": league.name,
        "chaos_per_divine": league.chaos_per_divine,
        "prices_updated_at": league.prices_updated_at.isoformat() if league.prices_updated_at else None,
        "vaal_orb_ninja": currency.get("Vaal Orb"),
        "vaal_orb_used": costs.vaal_orb,
        "lens_ninja": currency.get(TEMPLE),
        "lens_used": costs.lens,
    }


def market_for_league(session: Session, league: League, vaal_cost=None, lens_cost=None) -> dict:
    """Every gem ranked by average profit, and every gem ranked by what leveling it adds."""
    rules, gems, currency = _load(session, league)
    costs = _costs(currency, vaal_cost, lens_cost)
    evs = [ev for g in gems.values() if (ev := evaluate(g, costs, rules)) is not None]
    evs.sort(key=lambda e: -e.single.profit)
    return {**_context(league, costs, currency), "gems": evs, "leveling": leveling(gems, costs.gcp)}


def gem_for_league(
    session: Session, league: League, name: str, gem_cost=None, vaal_cost=None, lens_cost=None
) -> dict | None:
    rules, gems, currency = _load(session, league)
    gem = gems.get(name)
    if gem is None:
        return None
    costs = _costs(currency, vaal_cost, lens_cost)
    return {**_context(league, costs, currency), "gem": evaluate(gem, costs, rules, gem_cost, detail=True)}
