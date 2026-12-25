"""Rebuild app/data/gems.json: what poe.ninja doesn't say about each gem.

    python -m app.update_gem_data

Run it when a patch adds or changes gems. For every gem it stores the max level, the total experience to get there
from level 1, whether a vendor sells it, and the text of its in-game tooltip at max level. Sources:

* RePoE's export of the game files, for everything except vendors.
* exile-leveling's quest data, also made from the game files, for which gems the town vendors, Siosa and Lilly Roth sell.
"""
import json
import re

import httpx

from .config import settings
from .models import utcnow
from .tools.gems import GEM_BUILT_FILE, GEM_DATA_FILE, START_QUALITY

GEMS_URL = "https://repoe-fork.github.io/gems.min.json"
VENDORS_URL = "https://raw.githubusercontent.com/HeartofPhos/exile-leveling/main/common/data/json/quests.json"

# Tags in the export that the game doesn't show on the gem, and the ones it words differently.
HIDDEN_TAGS = {"strength", "dexterity", "intelligence", "grants_active_skill", "low_max_level"}
TAG_NAMES = {"area": "AoE", "random_element": "Random Element"}
COSTS = {"Mana": "{} Mana", "Life": "{} Life", "ES": "{} Energy Shield", "ManaPerMinute": "{} Mana per second",
         "ManaPercentPerMinute": "{}% Mana per second", "ManaPercent": "{}% Mana"}
RESERVATIONS = {"mana_flat": "{} Mana", "mana_percent": "{}% Mana", "life_percent": "{}% Life"}
# How the export's quality texts scale a stat.
SCALES = {
    "milliseconds_to_seconds": 1 / 1000,
    "locations_to_metres": 1 / 10,
    "divide_by_one_hundred": 1 / 100,
    "divide_by_ten": 1 / 10,
    "per_minute_to_per_second": 1 / 60,
    "negate": -1,
}


def _num(v: float) -> str:
    return f"{round(v, 2):g}"


def _clean(text: str) -> str:
    """Drop the export's markup: "[DamageFaster|Faster]" is shown as "Faster"."""
    return re.sub(r"\[(?:[^\]|]*\|)?([^\]]*)\]", r"\1", text).replace("\r", "")


def quality_text(template: str, stats: dict[str, float]) -> str:
    """What START_QUALITY% quality adds. `stats` holds the gain for 1000% quality."""

    def fill(m: re.Match) -> str:
        stat, _, scale = m[1].partition("/")
        value = stats[stat] * START_QUALITY / 1000
        if scale:
            value *= next(v for k, v in SCALES.items() if scale.startswith(k))
        # A gain on a plain number or on "% to something" is written with a plus, as the game does.
        after = template[m.end():]
        plus = value > 0 and template[: m.start()][-1:] != "+" and (not after.startswith("%") or after.startswith("% to "))
        return ("+" if plus else "") + _num(value)

    text = re.sub(r"\{([^}]*)\}", fill, template)
    text = re.sub(r"^Base (radius|duration) is (\+\S+ \w+)", r"\2 to base \1", text, flags=re.M)
    opposite = {"increased": "reduced", "reduced": "increased", "more": "less", "less": "more"}
    text = re.sub(r"-([\d.]+)% (increased|reduced|more|less)", lambda m: f"{m[1]}% {opposite[m[2]]}", text)
    return _clean(text)


def tooltip(gem: dict) -> dict:
    """The parts of the in-game tooltip at max level; anything the gem doesn't have is left out."""
    level = str(gem["base_item"]["max_level"])
    static, at = gem["static"], gem["per_level"].get(level, {})

    def get(key):
        return at.get(key, static.get(key))

    def joined(names: dict, values: dict | None) -> str:
        return ", ".join(
            names.get(k, "{} " + k).format(_num(v / 60 if k.endswith("PerMinute") else v)) for k, v in (values or {}).items() if v
        )

    props: list[tuple[str, str]] = []
    if vaal := static.get("vaal"):
        props.append(("Souls Per Use", _num(vaal["souls"])))
    if text := joined(RESERVATIONS, get("reservations")):
        props.append(("Reservation", text))
    if text := joined(COSTS, get("costs")):
        props.append(("Cost", text))
    if gem["is_support"] and get("cost_multiplier") not in (None, 100):
        props.append(("Cost & Reservation Multiplier", f"{_num(get('cost_multiplier'))}%"))
    if cooldown := get("cooldown"):
        uses = get("stored_uses") or 1
        props.append(("Cooldown Time", f"{cooldown / 1000:.2f} sec" + (f" ({uses} uses)" if uses > 1 else "")))
    tags = gem.get("tags") or []
    if not gem["is_support"] and "attack" not in tags and gem.get("cast_time") is not None:
        props.append(("Cast Time", f"{gem['cast_time'] / 1000:.2f} sec" if gem["cast_time"] else "Instant"))
    if crit := get("crit_chance"):
        props.append(("Critical Strike Chance", f"{crit / 100:.2f}%"))
    # The export stores these three as the difference from 100%.
    if (speed := get("attack_speed_multiplier")) is not None:
        props.append(("Attack Speed", f"{100 + speed}% of base"))
    if (damage := get("damage_multiplier")) is not None:
        props.append(("Attack Damage", f"{_num(100 + damage / 100)}% of base"))
    if (added := get("damage_effectiveness")) is not None:
        props.append(("Effectiveness of Added Damage", f"{100 + added}%"))

    texts = {**(static.get("stat_text") or {}), **(at.get("stat_text") or {})}
    needs = [f"Level {n}" if (n := get("required_level")) else ""]
    attributes = {**(static.get("stat_requirements") or {}), **(at.get("stat_requirements") or {})}
    needs += [f"{attributes[a]} {a.title()}" for a in ("str", "dex", "int") if attributes.get(a)]
    out = {
        "color": gem.get("color"),
        "tags": ", ".join(TAG_NAMES.get(t, t.title()) for t in tags if t not in HIDDEN_TAGS),
        "props": props,
        "requires": ", ".join(n for n in needs if n),
        "description": _clean(
            ((gem.get("support_gem") or {}) if gem["is_support"] else (gem.get("active_skill") or {})).get(
                "support_text" if gem["is_support"] else "description"
            )
            or ""
        ),
        "stats": [_clean(texts[k]) for k in gem.get("tooltip_order") or [] if texts.get(k)],
        "quality": [t for q in static.get("quality_stats") or [] if (t := quality_text(q["stat"], q["stats"]))],
    }
    return {k: v for k, v in out.items() if v}


def vendor_gems(quests: dict) -> set[str]:
    """Item ids of everything some vendor sells. Vendors sell every quest reward, even ones the data lists no vendor for."""
    offers = [offer for q in quests.values() for offer in q["reward_offers"].values()]
    return {item for offer in offers for item in (*offer["vendor"], *offer["quest"])}


def extract(export: dict, quests: dict) -> dict[str, dict]:
    sold = vendor_gems(quests)
    out: dict[str, dict] = {}
    for key, gem in export.items():
        base = gem.get("base_item")
        # Royale has its own copies of some gems, and replaced gems stay in the files as "ConvocationOld".
        if not base or key.endswith(("Royale", "Old")):
            continue
        name, top = gem["display_name"], base["max_level"]
        out[name] = {
            "max_level": top,
            "xp": gem["per_level"].get(str(top), {}).get("experience") or None,  # already a running total
            # A transfigured gem shares its item id with the normal one, but vendors only sell the normal one.
            "vendor": base["id"] in sold and name == base["display_name"],
            "tooltip": tooltip(gem),
        }
    return dict(sorted(out.items()))


def _fetch(url: str) -> dict:
    r = httpx.get(url, headers={"User-Agent": settings.ninja_user_agent}, timeout=120, follow_redirects=True)
    r.raise_for_status()
    return r.json()


def main() -> None:
    gems = extract(_fetch(GEMS_URL), _fetch(VENDORS_URL))
    sold = sum(g["vendor"] for g in gems.values())
    if len(gems) < 500 or sold < 300:
        raise SystemExit(f"Only {len(gems)} gems, {sold} from vendors: a source has probably changed. Nothing written.")
    lines = ",\n".join(f"  {json.dumps(name)}: {json.dumps(gem, ensure_ascii=False)}" for name, gem in gems.items())
    GEM_DATA_FILE.parent.mkdir(exist_ok=True)
    GEM_DATA_FILE.write_text("{\n" + lines + "\n}\n", encoding="utf-8")
    GEM_BUILT_FILE.write_text(json.dumps({"built": utcnow().isoformat(timespec="seconds")}) + "\n", encoding="utf-8")
    print(f"Wrote {len(gems)} gems ({sold} from vendors) to {GEM_DATA_FILE}")


if __name__ == "__main__":
    main()
