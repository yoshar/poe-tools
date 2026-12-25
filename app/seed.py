"""Starting game data, loaded once into an empty database.

From then on app/wiki_sync.py keeps it up to date. Don't update the lists here: a patch that was never synced is
compared with them to tell the wiki's changes from edits made by hand.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import GarishOutcome, KingsmarchReward, Patch, T0Unique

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


# Kingsmarch port reward pools: (port, item, weight, effect, note).
# Runegraft weights: PoE Wiki Runegraft page, tiers 30/20/10/3/2/1 from a 30,333-runegraft sample (3.28).
# Tattoo weights: PoE Wiki Tattoo page, within-tribe weights 3/3/3/1/1 (Kitava 4/2/2/2/1); every tribe totals
# about 11, which matches the wiki's note that tribes are about equally likely. Effects from the wiki's item data.
KINGSMARCH_REWARDS = [
    ('Riben Fell', 'Runegraft of Quaffing', 30, 'Non-instant Mana Recovery from Flasks is also Recovered as Life\n25% reduced Mana Recovery from Flasks', ''),
    ('Riben Fell', 'Runegraft of the Agile', 30, "Elusive's Effect on you is increased instead for the first 2 seconds", ''),
    ('Riben Fell', 'Runegraft of the Bound', 30, '20% increased bonuses gained from Equipped Gloves\n20% reduced bonuses gained from Equipped Boots', ''),
    ('Riben Fell', 'Runegraft of the Imbued', 30, 'Tinctures applied to you have 30% increased Effect while affected by no Flasks', ''),
    ('Riben Fell', 'Runegraft of the Sinistral', 30, '10% more Attack speed with Offhand', ''),
    ('Riben Fell', 'Runegraft of Refraction', 20, 'Fire at most 1 Projectile\nProjectiles Fork\nProjectiles Chain an additional time', ''),
    ('Riben Fell', 'Runegraft of Suffering', 20, '50% increased Damage with Damaging Ailments you inflict while you have that same Ailment on you', ''),
    ('Riben Fell', 'Runegraft of the Fortress', 20, '10% reduced Attributes\n40% increased Global Defences', ''),
    ('Riben Fell', 'Runegraft of Rotblood', 3, 'Enemies Poisoned by you have 10% of Physical Damage they deal converted to Chaos', ''),
    ('Riben Fell', 'Runegraft of Gemcraft', 2, '+1 to Level of all non-Exceptional Support Gems', ''),
    ('Riben Fell', 'Runegraft of the Angler', 0.5, 'All hits are Critical Strikes while holding a Fishing Rod', 'Weight is a guess: the wiki only says under 0.1%'),
    ('Pondium', 'Runegraft of Blasphemy', 30, '30% chance to Curse non-Cursed Enemies with a random Hex on Hit', ''),
    ('Pondium', 'Runegraft of Connection', 30, 'Link Skills have 50% increased range', ''),
    ('Pondium', 'Runegraft of Resurgence', 20, 'Arcane Surge also grants 15% increased Life Regeneration Rate to you', ''),
    ('Pondium', 'Runegraft of Treachery', 20, 'Auras from your Skills which affect Allies also affect Enemies\n15% increased Reservation Efficiency of Skills', ''),
    ('Pondium', 'Runegraft of the Fortress', 20, '10% reduced Attributes\n40% increased Global Defences', ''),
    ('Pondium', 'Runegraft of the Novamark', 20, 'Nova Spells Cast at a Marked target instead of around you if possible', ''),
    ('Pondium', 'Runegraft of Loyalty', 10, '40% chance for Elemental Ailments inflicted on you to be inflicted on a Minion within 4 metres instead', ''),
    ('Pondium', 'Runegraft of Time', 10, '20% chance for Skills to not consume a Cooldown on use', ''),
    ('Pondium', 'Runegraft of the Spellbound', 10, 'Spells have Added Spell Damage equal to 30% of Physical Damage of your Equipped Two handed Weapon', ''),
    ('Pondium', 'Runegraft of the Warp', 10, 'Debuffs on you expire 30% faster\nBuffs on you expire 30% slower', ''),
    ('Pondium', 'Runegraft of the Witchmark', 3, 'Spells Cost +8% of Life\nSpells deal added Chaos Damage equal to 2% of your maximum Life', ''),
    ('Pondium', 'Runegraft of Gemcraft', 2, '+1 to Level of all non-Exceptional Support Gems', ''),
    ('Pondium', 'Runegraft of the Angler', 0.5, 'All hits are Critical Strikes while holding a Fishing Rod', 'Weight is a guess: the wiki only says under 0.1%'),
    ('Kalguur', 'Runegraft of Bellows', 30, '100% increased Warcry Speed if you have not Warcried Recently', ''),
    ('Kalguur', 'Runegraft of Restitching', 30, '40% of Damage taken from Critical Strikes Recouped as Life', ''),
    ('Kalguur', 'Runegraft of the Combatant', 30, '50% increased Attack Damage against Enemies with a higher percentage of their Life remaining than you', ''),
    ('Kalguur', 'Runegraft of the Jeweller', 30, '10% increased Damage for each unlinked Socket in Equipped Two Handed Weapon', ''),
    ('Kalguur', 'Runegraft of the River', 30, '20% chance on reaching Low Life to recover to Full Life', ''),
    ('Kalguur', 'Runegraft of Consecration', 20, 'Consecrated Ground you create grants 30% increased Mana Regeneration Rate to you and Allies', ''),
    ('Kalguur', 'Runegraft of Rallying', 20, 'Gain 1 Fortification per 5 Valour consumed to place a Banner', ''),
    ('Kalguur', 'Runegraft of the Fortress', 20, '10% reduced Attributes\n40% increased Global Defences', ''),
    ('Kalguur', 'Runegraft of the Soulwick', 3, 'Gain 1 Vaal Soul per second', ''),
    ('Kalguur', 'Runegraft of Fury', 2, 'Gain 3 Rage when you use a Life Flask', ''),
    ('Kalguur', 'Runegraft of Gemcraft', 2, '+1 to Level of all non-Exceptional Support Gems', ''),
    ('Kalguur', 'Runegraft of Stability', 1, 'Your Lucky or Unlucky effects are instead Unexciting', ''),
    ('Kalguur', 'Runegraft of the Angler', 0.5, 'All hits are Critical Strikes while holding a Fishing Rod', 'Weight is a guess: the wiki only says under 0.1%'),
    ('Ngakanu', 'Tattoo of the Ngamahu Firewalker', 3, '+6% to Fire Resistance', ''),
    ('Ngakanu', 'Tattoo of the Ngamahu Shaman', 3, '10% reduced Ignite Duration on you', ''),
    ('Ngakanu', 'Tattoo of the Ngamahu Warrior', 3, '5% increased Fire Damage', ''),
    ('Ngakanu', 'Tattoo of the Rongokurai Brute', 3, '10% increased Stun Threshold', ''),
    ('Ngakanu', 'Tattoo of the Rongokurai Goliath', 3, '10% increased Stun Duration on Enemies', ''),
    ('Ngakanu', 'Tattoo of the Rongokurai Warrior', 3, '6% increased Armour', ''),
    ('Ngakanu', 'Tattoo of the Tasalio Bladedancer', 3, 'Attacks have 5% chance to Maim on Hit', ''),
    ('Ngakanu', 'Tattoo of the Tukohama Brawler', 3, '10% chance to Knock Enemies Back on hit', ''),
    ('Ngakanu', 'Tattoo of the Tukohama Shaman', 3, 'Regenerate 0.3% of Life per second', ''),
    ('Ngakanu', 'Tattoo of the Tukohama Warrior', 3, 'Melee Hits which Stun have 5% chance to Fortify', ''),
    ('Ngakanu', 'Tattoo of the Kitava Blood Drinker', 2, '0.5% of Attack Damage Leeched as Life', ''),
    ('Ngakanu', 'Tattoo of the Kitava Rebel', 2, '10% chance to Avoid Bleeding', ''),
    ('Ngakanu', 'Tattoo of the Kitava Warrior', 2, '5% increased Global Physical Damage', ''),
    ('Ngakanu', 'Tattoo of the Kitava Shaman', 1, 'Attacks have 5% chance to cause Bleeding', ''),
    ('Ngakanu', 'Tattoo of the Ngamahu Warmonger', 1, '5% chance to Ignite', ''),
    ('Ngakanu', 'Tattoo of the Ngamahu Woodcarver', 1, '5% increased Totem Life', ''),
    ('Ngakanu', 'Tattoo of the Rongokurai Guard', 1, 'Guard Skills have 6% increased Duration', ''),
    ('Ngakanu', 'Tattoo of the Tukohama Warcaller', 1, '8% increased Warcry Cooldown Recovery Rate', ''),
    ('Ngakanu', 'Tattoo of the Tukohama Warmonger', 1, '5% increased Melee Damage', ''),
    ('Ngakanu', 'Tattoo of the Valako Shieldbearer', 1, '+1% Chance to Block Attack Damage', ''),
    ('Ngakanu', 'Journey Tattoo of the Body', 0.1, '+25 to maximum Life per Allocated Journey Tattoo of the Body', 'Weight is a guess: the wiki only says Journey tattoos are much rarer'),
    ('Te Onui', 'Tattoo of the Arohongui Moonwarden', 3, '+6% to Cold Resistance', ''),
    ('Te Onui', 'Tattoo of the Arohongui Scout', 3, '10% chance to Avoid being Chilled\n10% chance to Avoid being Frozen', ''),
    ('Te Onui', 'Tattoo of the Arohongui Warrior', 3, '5% increased Cold Damage', ''),
    ('Te Onui', 'Tattoo of the Ramako Archer', 3, '5% increased Global Accuracy Rating', ''),
    ('Te Onui', 'Tattoo of the Ramako Scout', 3, '6% increased Evasion Rating', ''),
    ('Te Onui', 'Tattoo of the Ramako Sniper', 3, '5% increased Projectile Speed', ''),
    ('Te Onui', 'Tattoo of the Tasalio Tideshifter', 3, '10% chance to Avoid being Stunned', ''),
    ('Te Onui', 'Tattoo of the Tawhoa Naturalist', 3, '8% increased Life Recovery from Flasks', ''),
    ('Te Onui', 'Tattoo of the Tawhoa Scout', 3, '10% chance to Avoid being Poisoned', ''),
    ('Te Onui', 'Tattoo of the Ramako Fleetfoot', 1, '2% increased Movement Speed', ''),
    ('Te Onui', 'Tattoo of the Ramako Shaman', 1, '+2% chance to Suppress Spell Damage', ''),
    ('Te Onui', 'Tattoo of the Tasalio Scout', 1, '4% increased Effect of your Marks', ''),
    ('Te Onui', 'Tattoo of the Tasalio Warrior', 1, '5% chance to Blind Enemies on Hit with Attacks', ''),
    ('Te Onui', 'Tattoo of the Tawhoa Herbalist', 1, '4% increased Flask Effect Duration', ''),
    ('Te Onui', 'Journey Tattoo of the Mind', 0.1, '+30 to maximum Mana per Allocated Journey Tattoo of the Mind', 'Weight is a guess: the wiki only says Journey tattoos are much rarer'),
    ('Moti Aro', 'Tattoo of the Kitava Heart Eater', 4, 'Killing Blows have 4% chance to Consume corpses to recover 10% of Maximum Life', ''),
    ('Moti Aro', 'Tattoo of the Hinekora Deathwarden', 3, '6% reduced Effect of Curses on you', ''),
    ('Moti Aro', 'Tattoo of the Hinekora Shaman', 3, '8% increased Mana Regeneration Rate', ''),
    ('Moti Aro', 'Tattoo of the Hinekora Warrior', 3, '3% increased maximum Energy Shield', ''),
    ('Moti Aro', 'Tattoo of the Tasalio Shaman', 3, '5% chance to Hinder Enemies on Hit with Spells', ''),
    ('Moti Aro', 'Tattoo of the Tawhoa Warrior', 3, '5% increased Chaos Damage', ''),
    ('Moti Aro', 'Tattoo of the Valako Scout', 3, '10% reduced Effect of Shock on you', ''),
    ('Moti Aro', 'Tattoo of the Valako Stormrider', 3, '+6% to Lightning Resistance', ''),
    ('Moti Aro', 'Tattoo of the Valako Warrior', 3, '5% increased Lightning Damage', ''),
    ('Moti Aro', 'Tattoo of the Arohongui Shaman', 1, '5% increased Effect of Herald Buffs on you', ''),
    ('Moti Aro', 'Tattoo of the Arohongui Warmonger', 1, '5% chance to Freeze', ''),
    ('Moti Aro', 'Tattoo of the Hinekora Storyteller', 1, '+3% to Chaos Resistance', ''),
    ('Moti Aro', 'Tattoo of the Hinekora Warmonger', 1, 'Minions have 5% increased maximum Life', ''),
    ('Moti Aro', 'Tattoo of the Rongokurai Turtle', 1, 'You take 5% reduced Extra Damage from Critical Strikes', ''),
    ('Moti Aro', 'Tattoo of the Tawhoa Shaman', 1, '5% chance to Poison on Hit', ''),
    ('Moti Aro', 'Tattoo of the Valako Shaman', 1, '5% chance to Shock', ''),
    ('Moti Aro', 'Journey Tattoo of the Soul', 0.1, '+40 to maximum Energy Shield per Allocated Journey Tattoo of the Soul', 'Weight is a guess: the wiki only says Journey tattoos are much rarer'),
]


def kingsmarch_rows() -> list[KingsmarchReward]:
    return [KingsmarchReward(port=p, name=n, weight=w, effect=e, note=note) for p, n, w, e, note in KINGSMARCH_REWARDS]


def garish_rows() -> list[GarishOutcome]:
    return [GarishOutcome(name=n, base_type=b) for n, b in GARISH_OUTCOMES]


def t0_rows() -> list[T0Unique]:
    return [T0Unique(name=n, base_type=b, item_class=c, note=note) for n, b, c, note in T0_UNIQUES]


def seed_if_empty(session: Session) -> None:
    if session.scalar(select(Patch.id).limit(1)) is not None:
        return
    patch = Patch(name="Covens", is_current=True, notes="Initial data from the Garish Power spreadsheet.")
    patch.garish_outcomes = garish_rows()
    patch.t0_uniques = t0_rows()
    patch.kingsmarch_rewards = kingsmarch_rows()
    session.add(patch)
    session.commit()
