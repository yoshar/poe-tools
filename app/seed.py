"""Starting game data, loaded once into an empty database."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import GarishOutcome, Patch, T0Unique

# From the original spreadsheet: PoE Wiki unique jewels with drop enabled and not drop restricted,
# matching the 14 outcomes on The Garish Power wiki page.
GARISH_OUTCOMES = [
    ("Unnatural Instinct", "Viridian Jewel"),
    ("Stormshroud", "Viridian Jewel"),
    ("Inspired Learning", "Crimson Jewel"),
    ("Intuitive Leap", "Viridian Jewel"),
    ("Bloodnotch", "Crimson Jewel"),
    ("Immutable Force", "Crimson Jewel"),
    ("Ancestral Vision", "Viridian Jewel"),
    ("Unending Hunger", "Cobalt Jewel"),
    ("Might of the Meek", "Crimson Jewel"),
    ("Lioneye's Fall", "Viridian Jewel"),
    ("Pure Talent", "Viridian Jewel"),
    ("Firesong", "Crimson Jewel"),
    ("Witchbane", "Cobalt Jewel"),
    ("Dead Reckoning", "Cobalt Jewel"),
]

# Tier 0 drop-anywhere uniques, from https://www.poewiki.net/wiki/Guide:Analysis_of_unique_item_tiers
# (updated 2026-11-16). (name, base type, item class, note)
T0_UNIQUES = [
    ("Soul Taker", "Siege Axe", "One Hand Axe", ""),
    ("Marohi Erqi", "Karui Maul", "Two Hand Mace", ""),
    ("Rakiata's Dance", "Engraved Greatsword", "Two Hand Sword", ""),
    ("Ephemeral Edge", "Dusk Blade", "One Hand Sword", "T0 by Inscribed Ultimatum since 3.29; dust value says T3"),
    ("Varunastra", "Vaal Blade", "One Hand Sword", "T0 by Inscribed Ultimatum since 3.25; dust value says T2"),
    ("Jiquani's Potential", "Imperial Staff", "Staff", "T0 from 3.28"),
    ("Bino's Kitchen Knife", "Slaughter Knife", "Dagger", ""),
    ("Divinarius", "Imperial Skean", "Dagger", ""),
    ("Bloodseeker", "Hellion's Paw", "Claw", ""),
    ("Essentia Sanguis", "Vaal Claw", "Claw", ""),
    ("Lioneye's Glare", "Imperial Bow", "Bow", ""),
    ("Voltaxic Rift", "Spine Bow", "Bow", ""),
    ("The Squire", "Elegant Round Shield", "Shield", ""),
    ("Headhunter", "Leather Belt", "Belt", ""),
    ("Mageblood", "Heavy Belt", "Belt", ""),
    ("Defiance of Destiny", "Paua Amulet", "Amulet", "T0 by dust value since 3.25"),
    ("Kalandra's Touch", "Ring", "Ring", ""),
    ("Reefbane", "Fishing Rod", "Fishing Rod", "Its own tier, even rarer than T0"),
]


def t0_rows() -> list[T0Unique]:
    return [T0Unique(name=n, base_type=b, item_class=c, note=note) for n, b, c, note in T0_UNIQUES]


def seed_if_empty(session: Session) -> None:
    if session.scalar(select(Patch.id).limit(1)) is not None:
        return
    patch = Patch(name="Covens", is_current=True, notes="Initial data from the Garish Power spreadsheet.")
    patch.garish_outcomes = [GarishOutcome(name=n, base_type=b) for n, b in GARISH_OUTCOMES]
    patch.t0_uniques = t0_rows()
    session.add(patch)
    session.commit()
