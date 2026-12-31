"""Gem corruption: is it worth hitting a gem with a Vaal Orb, and then with a Lapidary Lens?

Corruption rules (PoE 3.30), kept per patch in `Patch.gem_rules` and editable in /admin:

* **Vaal Orb** on a gem rolls one of four results: nothing, level +1/-1, quality up or down by 1 to 10 points,
  or the Vaal version of the gem (nothing happens if there isn't one).
* **Lapidary Lens** (Doryani's Institute, tier 3) corrupts an already corrupted gem a second time, with
  the same results except that "nothing" is replaced by destroying the gem and a quality roll can be 0. One temple does one gem, so a use costs what a temple does.
* A corrupted gem never goes above its maximum level + 1, or above 23% quality.
* The quality of some exceptional support gems only adds experience, so quality results change nothing for them.

Everything except `*_for_league` is pure: prices in, numbers out.
"""
import json
from collections import defaultdict
from dataclasses import dataclass, field
from functools import cache, cached_property
from pathlib import Path
from typing import NamedTuple

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..config import settings
from ..items import item_view, price_warnings
from ..models import ItemPrice, League, Patch

QUALITY_CAP = 23
START_QUALITY = 20  # quality a gem normally has before it's corrupted
QUALITY_ROLL = 10  # a quality result moves it by up to this many points either way, each equally likely
TEMPLE = "Doryani's Institute (Tier 3)"  # poe.ninja's name for a temple with a Lapidary Lens; one gem per temple
# Vaal gems that aren't just "Vaal " + the skill's name.
VAAL_NAMES = {
    "Dominating Blow": "Vaal Domination",
    "Purity of Fire": "Vaal Impurity of Fire",
    "Purity of Ice": "Vaal Impurity of Ice",
    "Purity of Lightning": "Vaal Impurity of Lightning",
}
SAME_PRICE = 0.75  # a worse copy selling for at least this share of a better one means buyers don't care
MIN_TARGET_SHARE = 0.05  # don't call a result a target when it brings in less of the winnings than this
UNRELIABLE_SHARE = 0.25  # flag a gem when more than this share of its value rests on weak prices
# Leveling: a price is weak with fewer observations or priced days (of 7) than this.
MIN_SAMPLES = 5
MIN_DAYS_PRICED = 5
BUY_MATTERS_SHARE = 0.1  # a weak level 1 price only matters when it's at least this share of the max level one
RARE_LISTINGS = 100  # rare: a level 1 copy costs over a divine and fewer than this are listed

# {name: {"max_level", "xp", "vendor", "tooltip"}} from the game files; rebuilt by `python -m app.update_gem_data`.
GEM_DATA_FILE = Path(__file__).parent.parent / "data" / "gems.json"
GEM_BUILT_FILE = GEM_DATA_FILE.with_name("gems_built.json")  # when that was, for /refreshes


@cache
def gem_data() -> dict[str, dict]:
    return json.loads(GEM_DATA_FILE.read_text(encoding="utf-8"))


def gem_item(name: str, row: ItemPrice) -> dict:
    """item_view with the gem tooltip instead of an item's mods."""
    view, known = item_view(name, "", row), gem_data().get(name)
    if known:
        view["details"] = {"gem": {"max_level": known["max_level"], **known["tooltip"]}}
    return view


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


class State(NamedTuple):  # a plain tuple hashes much faster, and these are looked up a million times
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
        # The wiki: a Vaal Orb adds or subtracts 1 to 10, the lens rolls anywhere from -10 to +10.
        rolls = [d for d in range(-QUALITY_ROLL, QUALITY_ROLL + 1) if d or lens]
        each = quality / total / len(rolls)
        for d in rolls:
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


@dataclass(eq=False)  # hashed by identity, for the caches
class Gem:
    name: str
    rows: list[ItemPrice]
    vaal_rows: list[ItemPrice]
    vaal_name: str | None
    max_level: int
    quality_matters: bool
    xp: int | None = None  # total experience from level 1 to max level
    vendor: bool = False  # sold by an NPC

    @property
    def has_vaal(self) -> bool:
        return self.vaal_name is not None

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

    def _same_price(self, worse: State, better: State) -> bool:
        a, b = self.price(worse), self.price(better)
        if a.chaos is None or not a.exact or a.warnings:
            return False
        if b.chaos is None or not b.exact:
            return True  # only the worse copy is traded
        return not b.warnings and a.chaos >= SAME_PRICE * b.chaos

    @cached_property
    def any_level_at_cap(self) -> bool:
        """Buyers want the 23% quality whatever the level: a level 1 copy sells like a max-level one."""
        return self.quality_matters and self._same_price(State(1, QUALITY_CAP), State(self.max_level, QUALITY_CAP))

    @cache
    def any_quality_at(self, level: int, vaal: bool) -> bool:
        """Buyers want the level whatever the quality: a copy without quality sells like a 20% one."""
        return not self.quality_matters or self._same_price(State(level, 0, vaal), State(level, START_QUALITY, vaal))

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
    """Highest level without corruption, read off the levels poe.ninja lists: for gems too new for gems.json."""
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


def possible_vaal_names(name: str) -> list[str]:
    """Every name `vaal_name` could look for or return."""
    bases = [name]
    while " of " in bases[-1]:
        bases.append(bases[-1].rsplit(" of ", 1)[0])
    return [VAAL_NAMES.get(name, "Vaal " + name)] + [f"Vaal {b}" for b in bases] + [f"Vaal {b} ({name})" for b in bases[1:]]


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
        data = gem_data().get(name) or {}
        max_level = data.get("max_level") or natural_max_level(lines)
        if any(not r.corrupted and _level(r) > max_level for r in lines):
            # The game files list Lightning Tendrils as a single-level gem, but it's traded at 20.
            data, max_level = {**data, "xp": None}, natural_max_level(lines)
        gems[name] = Gem(
            name,
            lines,
            by_name.get(vaal, []),
            vaal,
            max_level,
            name not in xp,
            xp=data.get("xp"),
            vendor=data.get("vendor", False),
        )
    return gems


@dataclass
class Costs:
    vaal_orb: float
    lens: float
    gcp: float | None = None  # Gemcutter's Prism, for gems only sold without quality
    rolls: dict = field(default_factory=dict)  # corruption results already worked out; most gems share them


def input_price(gem: Gem, costs: Costs, lv: int) -> tuple[Price, int, str]:
    """The cheapest way to an uncorrupted gem of this level with 20% quality: its price, quality, and how."""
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
    name: str  # the Vaal version's name when it turned into one
    level: str  # "21", or "Any" when buyers don't care
    quality: str  # "23%", "Under 20%", or "Any"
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
    start_level: int
    start_levels: list[int]  # levels worth starting from: max, and 1 when quality is what might sell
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
    targets: list[Outcome] = field(default_factory=list)  # results worth more than they cost, best first
    outcomes: list[Outcome] = field(default_factory=list)
    double_outcomes: list[Outcome] = field(default_factory=list)
    # What static/gem_costs.js needs to redo the sums for a visitor's own costs. Results that work out the same are merged:
    # [chance, sells for, average value after the lens, unreliable part of each of those two]
    paths: list[list[float]] = field(default_factory=list)
    results: list[dict] = field(default_factory=list)  # those that sell for more than the gem costs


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


def _describe(gem: Gem, s: State) -> tuple[str, str, str]:
    """Name, level and quality as a buyer sees them. Results that share all three have their chances added up."""
    # poe.ninja's "Vaal Arc (Arc of Surging)" is what players call Vaal Arc of Surging.
    name = (VAAL_NAMES.get(gem.name) or f"Vaal {gem.name}") if s.vaal else gem.name
    if not gem.quality_matters:
        return name, str(s.level), "Any"
    if s.quality == QUALITY_CAP:
        any_level = not s.vaal and s.level <= gem.max_level and gem.any_level_at_cap
        return name, "Any" if any_level else str(s.level), f"{QUALITY_CAP}%"
    if gem.any_quality_at(s.level, s.vaal):
        return name, str(s.level), "Any"
    q = s.quality
    return name, str(s.level), "20%" if q == START_QUALITY else "21-22%" if q > START_QUALITY else "Under 20%"


def _outcomes(gem: Gem, chances: dict[State, float], price, cost: float, lens_gain=None) -> list[Outcome]:
    groups: dict[tuple[str, str, str], list[tuple[State, float]]] = defaultdict(list)
    for s, p in chances.items():
        groups[_describe(gem, s)].append((s, p))
    out = []
    for (name, level, quality), members in groups.items():
        chance = sum(p for _, p in members)
        prices = [price(s) for s, _ in members]
        value = sum(p * (pr.chaos or 0) for (_, p), pr in zip(members, prices)) / chance
        warnings = list(dict.fromkeys(w for pr in prices for w in pr.warnings))
        if any(pr.chaos is not None and not pr.exact for pr in prices):
            warnings.append("No exact poe.ninja price, so this uses the closest gem that is no better")
        listings = [pr.listings for pr in prices if pr.listings is not None]
        out.append(
            Outcome(
                name=name,
                level=level,
                quality=quality,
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


def start_levels(gem: Gem) -> list[int]:
    return sorted({gem.max_level, 1}, reverse=True) if gem.quality_matters else [gem.max_level]


def evaluate(
    gem: Gem, costs: Costs, rules: dict, gem_cost: float | None = None, detail: bool = False, start: int | None = None
):
    """Average profit of corrupting this gem once and twice, or None when the gem itself has no price.

    Starts from whichever level makes more with one Vaal Orb, unless `start` picks one: when only quality sells,
    a level 1 gem gets the same 23% for a fraction of the price.
    """
    levels = start_levels(gem)
    if start is None:
        evs = [ev for lv in levels if (ev := evaluate(gem, costs, rules, gem_cost, detail, lv)) is not None]
        # Reliable prices first, then profit.
        return max(evs, key=lambda e: (not e.unreliable, e.single.profit), default=None)
    start_price, quality, input_label = input_price(gem, costs, start)
    market_cost = start_price
    if gem_cost is not None:
        start_price, input_label = Price(gem_cost), input_label + " (your price)"
    if start_price.chaos is None:
        return None
    base = start_price.chaos + costs.vaal_orb

    prices: dict[State, Price] = {}

    def price(s: State) -> Price:
        if s not in prices:
            p = gem.price(s)
            plain = not s.vaal and s.level <= start and s.quality <= max(quality, START_QUALITY)
            if plain and market_cost.chaos is not None and not market_cost.warnings and (p.chaos or 0) > market_cost.chaos:
                # Nobody pays more for this than for a clean gem that's at least as good.
                p = Price(market_cost.chaos, market_cost.listings, exact=False)
            prices[s] = p
        return prices[s]

    def value(s: State | None) -> float:
        return price(s).chaos or 0.0 if s else 0.0

    def roll(s: State, lens: bool = False) -> dict[State | None, float]:
        key = (s, gem.max_level, gem.has_vaal, gem.quality_matters, lens)
        if key not in costs.rolls:
            costs.rolls[key] = corrupt(s, gem.max_level, gem.has_vaal, gem.quality_matters, rules, lens)
        return costs.rolls[key]

    first = roll(State(start, quality))
    second = {s: roll(s, lens=True) for s in first}

    after_lens = {s: sum(p * value(t) for t, p in second[s].items()) for s in first}
    lens_gains = {s: after_lens[s] - costs.lens - value(s) for s in first}

    def lens_paths(s: State, chance: float) -> list[tuple[float, float, float]]:
        return [(chance * p, base + costs.lens, value(t)) for t, p in second[s].items()]

    single = [(p, base, value(s)) for s, p in first.items()]
    double = [x for s, p in first.items() for x in lens_paths(s, p)]
    smart = [x for s, p in first.items() for x in (lens_paths(s, p) if lens_gains[s] > 0 else [(p, base, value(s))])]

    revenue = sum(r * p for p, _, r in single)
    weak = {s: value(s) if price(s).warnings else 0.0 for s in first}
    weak_share = sum(p * weak[s] for s, p in first.items()) / revenue if revenue else 1.0
    weak_after = {s: sum(q * value(t) for t, q in second[s].items() if t and price(t).warnings) for s in first}
    lens_weak = sum(p * (weak_after[s] if lens_gains[s] > 0 else weak[s]) for s, p in first.items())
    smart_revenue = sum(p * r for p, _, r in smart)
    lens_weak_share = lens_weak / smart_revenue if smart_revenue else 1.0
    row = next((r for r in gem.rows if r.icon), gem.rows[0])
    ev = GemEvaluation(
        name=gem.name,
        kind=gem.kind,
        gamble=gem.gamble,
        start_level=start,
        start_levels=levels,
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
        item=gem_item(gem.name, row),
    )
    outcomes = _outcomes(gem, first, price, base, lens_gains.get)
    wins = sorted((o for o in outcomes if o.profit > 0), key=lambda o: -o.chance * o.profit)
    total = sum(o.chance * o.profit for o in wins)
    ev.targets = [o for o in wins if o.chance * o.profit >= MIN_TARGET_SHARE * total]
    if not detail:
        paths: dict[tuple[float, ...], float] = defaultdict(float)
        for s, p in first.items():
            paths[tuple(round(v, 5) for v in (value(s), after_lens[s], weak[s], weak_after[s]))] += p
        ev.paths = [[round(p, 9), *k] for k, p in paths.items()]
        ev.results = [
            {"name": o.name, "level": o.level, "quality": o.quality, "chance": o.chance, "chaos": o.chaos}
            for o in outcomes if (o.chaos or 0) > start_price.chaos
        ]
    else:
        ev.outcomes = outcomes
        after: dict[State | None, float] = defaultdict(float)
        for s, p in first.items():
            for t, q in second[s].items():
                after[t] += p * q
        destroyed = after.pop(None, 0.0)
        ev.double_outcomes = _outcomes(gem, after, price, base + costs.lens)
        if destroyed:
            ev.double_outcomes.append(Outcome("Destroyed", "–", "–", destroyed, 0.0, -(base + costs.lens), None, []))
    return ev


# ------------------------------------------------------------------- leveling


@dataclass
class LevelingRow:
    name: str
    max_level: int
    buy: float
    sell: float
    profit: float
    xp: int | None  # experience to max level, None when it isn't known
    profit_per_100m: float | None
    with_quality: bool  # 20% quality goes on first to halve the experience; profit and xp include it
    buy_listings: int | None
    sell_listings: int | None
    vendor: bool
    rare: bool
    weak: bool
    warnings: list[str]
    item: dict


def weak_market(r: ItemPrice) -> list[str]:
    """Why a price can't be trusted.

    Listings alone don't tell: some gems list a hundred copies with two real observations behind the price, while
    a rare gem in demand has few listings but a price that is seen every day.
    """
    if r.sample_count is None:
        return price_warnings(None, r.listing_count)
    w = []
    if r.sample_count < MIN_SAMPLES:
        w.append(f"poe.ninja's price rests on only {r.sample_count} of its listings")
    if r.days_priced is not None and r.days_priced < MIN_DAYS_PRICED:
        w.append(f"only priced on {r.days_priced} of the last 7 days")
    return w


def leveling(gems: dict[str, Gem], gcp: float | None, chaos_per_divine: float | None) -> list[LevelingRow]:
    """Level 1 against max level, both uncorrupted and without quality, most profit per experience first."""
    out = []
    for gem in gems.values():
        lv = gem.max_level
        buy, top = gem.uncorrupted(1, 0), gem.uncorrupted(lv, 0)
        if buy is None or lv < 2:
            continue
        prisms = 0.0
        if top is not None:
            better = [r for r in gem.rows if not r.corrupted and _level(r) >= lv and r is not top]
            caps = [r for r in better if r.chaos_value < top.chaos_value and not _is_weak(r)]
            top = min(caps, key=lambda r: r.chaos_value, default=top)  # see _capped
        elif top := gem.uncorrupted(lv, START_QUALITY):
            # Most exceptional gems are only listed with quality, so take off what adding it costs. When quality is
            # only experience, a buyer doesn't pay for it.
            if gem.quality_matters:
                if gcp is None:
                    continue
                prisms = START_QUALITY * gcp
        else:
            continue
        sell = max(top.chaos_value - prisms, 0.0)
        profit, xp, with_quality = sell - buy.chaos_value, gem.xp, False
        if xp and not gem.quality_matters and gcp is not None:
            # 5% more experience per 1% quality, so 20% halves what the gem needs.
            boosted = profit - START_QUALITY * gcp
            if boosted / (xp / 2) > profit / xp:
                profit, xp, with_quality = boosted, round(xp / 2), True
        warnings = [f"Level {lv}: {w}" for w in weak_market(top)]
        if buy.chaos_value >= BUY_MATTERS_SHARE * sell:
            warnings = [f"Level 1: {w}" for w in weak_market(buy)] + warnings
        out.append(
            LevelingRow(
                name=gem.name,
                max_level=lv,
                buy=buy.chaos_value,
                sell=sell,
                profit=profit,
                xp=xp,
                profit_per_100m=profit / xp * 1e8 if xp else None,
                with_quality=with_quality,
                buy_listings=buy.listing_count,
                sell_listings=top.listing_count,
                vendor=gem.vendor,
                rare=bool(chaos_per_divine)
                and buy.chaos_value >= chaos_per_divine
                and buy.listing_count is not None
                and buy.listing_count < RARE_LISTINGS,
                weak=bool(warnings),
                warnings=warnings,
                item=gem_item(gem.name, top),
            )
        )
    out.sort(key=lambda r: (r.profit_per_100m is None, -(r.profit_per_100m or 0)))
    return out


# -------------------------------------------------------------------- database


def _load(session: Session, league: League, only: str | None = None):
    """`only`: one gem's name, to read just its rows and those of the Vaal gems it could turn into."""
    rules = rules_for(session.scalar(select(Patch).where(Patch.is_current)))
    query = select(ItemPrice).where(ItemPrice.league_id == league.id, ItemPrice.category == "SkillGem")
    if only is not None:
        query = query.where(or_(ItemPrice.name == only, ItemPrice.name.in_(possible_vaal_names(only))))
    rows = session.scalars(query)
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


def market_for_league(session: Session, league: League) -> dict:
    """Every gem ranked by average corruption profit. Own costs are applied in the browser (static/gem_costs.js)."""
    rules, gems, currency = _load(session, league)
    costs = _costs(currency, None, None)
    evs = [ev for g in gems.values() if (ev := evaluate(g, costs, rules)) is not None]
    evs.sort(key=lambda e: -e.single.profit)
    return {**_context(league, costs, currency), "gems": evs}


def leveling_for_league(session: Session, league: League) -> dict:
    """Every gem ranked by what leveling it from 1 to max adds per experience."""
    _, gems, currency = _load(session, league)
    return {
        "league": league.name,
        "prices_updated_at": league.prices_updated_at.isoformat() if league.prices_updated_at else None,
        "gems": leveling(gems, currency.get("Gemcutter's Prism"), league.chaos_per_divine),
    }


def gem_for_league(
    session: Session, league: League, name: str, gem_cost=None, vaal_cost=None, lens_cost=None, start=None
) -> dict | None:
    rules, gems, currency = _load(session, league, only=name)
    gem = gems.get(name)
    if gem is None:
        return None
    if start not in start_levels(gem):
        start = None
    costs = _costs(currency, vaal_cost, lens_cost)
    return {**_context(league, costs, currency), "gem": evaluate(gem, costs, rules, gem_cost, detail=True, start=start)}
