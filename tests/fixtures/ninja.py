"""Trimmed poe.ninja responses captured for Covens on 2026-11-27 (only the fields we use)."""


def _jewel(id_, name, base, chaos, listings, variant=None, corrupted=False):
    d = {"id": id_, "name": name, "baseType": base, "detailsId": name.lower().replace(" ", "-").replace("'", "") + "-" + base.lower().replace(" ", "-"),
         "chaosValue": chaos, "divineValue": round(chaos / 149.3, 2), "listingCount": listings, "count": 399}
    if variant:
        d["variant"] = variant
        d["detailsId"] += "-" + variant.lower().replace(" ", "-")
    if corrupted:
        d["corrupted"] = True
    slug = name.replace(" ", "").replace("'", "")
    d["icon"] = f"https://web.poecdn.com/gen/image/x/{slug}.png"
    return d


LEAGUES = [
    {"id": "Covens", "name": "Covens"},
    {"id": "Hardcore Covens", "name": "Hardcore Covens"},
    {"id": "Standard", "name": "Standard"},
    {"id": "Hardcore", "name": "Hardcore"},
]

CURRENCY = {
    "core": {"primary": "chaos", "secondary": "divine", "rates": {"divine": 0.0066}},
    "items": [
        {"id": "divine", "name": "Divine Orb", "category": "Currency", "detailsId": "divine-orb"},
        {"id": "vaal", "name": "Vaal Orb", "category": "Currency", "detailsId": "vaal-orb"},
        {"id": "gcp", "name": "Gemcutter's Prism", "category": "Currency", "detailsId": "gemcutters-prism"},
    ],
    "lines": [
        {"id": "divine", "primaryValue": 151.5, "volumePrimaryValue": 9000000},
        {"id": "vaal", "primaryValue": 1, "volumePrimaryValue": 500000},
        {"id": "gcp", "primaryValue": 0.5, "volumePrimaryValue": 500000},
    ],
}

UNIQUE_JEWELS = {
    "lines": [
        _jewel(100432, "Stormshroud", "Viridian Jewel", 849, 750),
        {**_jewel(7376, "Unnatural Instinct", "Viridian Jewel", 800, 1150),
         "explicitModifiers": [
             {"optional": False, "text": "Allocated Small Passive Skills in Radius grant nothing"},
             {"optional": False, "text": "Grants all bonuses of Unallocated Small Passive Skills in Radius"},
         ],
         "implicitModifiers": [{"optional": True, "text": "Item sells for much more to vendors"}],
         "flavourText": "\"I don't know how I know, \nI just know that I know.\""},
        _jewel(676, "Inspired Learning", "Crimson Jewel", 33, 2347),
        _jewel(677, "Intuitive Leap", "Viridian Jewel", 29, 865),
        _jewel(4858, "Might of the Meek", "Crimson Jewel", 20, 672),
        _jewel(1745, "Unending Hunger", "Cobalt Jewel", 15, 925),
        _jewel(103486, "Ancestral Vision", "Viridian Jewel", 10, 1804),
        _jewel(100351, "Immutable Force", "Crimson Jewel", 7, 2504),
        _jewel(103434, "Bloodnotch", "Crimson Jewel", 3, 1908),
        _jewel(754, "Lioneye's Fall", "Viridian Jewel", 2, 761),
        _jewel(2284, "Pure Talent", "Viridian Jewel", 2, 932),
        _jewel(362, "Dead Reckoning", "Cobalt Jewel", 1, 518),
        _jewel(100353, "Firesong", "Crimson Jewel", 1, 638),
        _jewel(100439, "Witchbane", "Cobalt Jewel", 1, 553),
        # Must be ignored by the Garish Power tool:
        _jewel(9001, "Foulborn Unnatural Instinct", "Viridian Jewel", 313645, 3, variant="No Notables, Grant Notables"),
        _jewel(9002, "Unnatural Instinct", "Viridian Jewel", 5000, 2, corrupted=True),
    ]
}

DIVINATION_CARDS = {
    "core": {"primary": "chaos", "secondary": "divine", "rates": {"divine": 0.006696}},
    "items": [
        {"id": "the-garish-power", "name": "The Garish Power", "category": "Cards", "detailsId": "the-garish-power"},
        {"id": "the-doctor", "name": "The Doctor", "category": "Cards", "detailsId": "the-doctor"},
    ],
    "lines": [
        {"id": "the-garish-power", "primaryValue": 29.67, "volumePrimaryValue": 2759, "maxVolumeCurrency": "chaos", "maxVolumeRate": 0.0337},
        {"id": "the-doctor", "primaryValue": 5700, "volumePrimaryValue": 120000, "maxVolumeCurrency": "divine", "maxVolumeRate": 0.026},
    ],
}


def _unique(name, base, chaos, listings, variant=None, links=None, corrupted=False, item_class=3):
    slug = (name + "-" + (variant or "") + "-" + base).lower().replace(" ", "-").replace("'", "")
    d = {"id": abs(hash(slug)) % 10**6, "name": name, "baseType": base, "detailsId": slug, "itemClass": item_class,
         "chaosValue": chaos, "divineValue": round(chaos / 151.5, 2), "listingCount": listings,
         "icon": "https://web.poecdn.com/gen/image/x/" + name.replace(" ", "") + ".png"}
    if variant:
        d["variant"] = variant
    if links:
        d["links"] = links
    if corrupted:
        d["corrupted"] = True
    return d


# Shapes and prices taken from poe.ninja Covens on 2026-11-29 (divine = 151.5c in these fixtures).
UNIQUE_ACCESSORIES = {
    "lines": [
        _unique("Foulborn Headhunter", "Leather Belt", 1998 * 151.5, 13, variant="Minimap Icons"),
        _unique("Mageblood", "Heavy Belt", 3197 * 151.5, 3, variant="5 Flasks", item_class=10),  # foil
        _unique("Original Sin", "Amethyst Ring", 1650 * 151.5, 33),
        _unique("Mageblood", "Heavy Belt", 278 * 151.5, 251, variant="4 Flasks"),
        _unique("Headhunter", "Leather Belt", 208.6 * 151.5, 217),
        _unique("Headhunter", "Leather Belt", 150 * 151.5, 4, corrupted=True),
        _unique("Stranglegasp", "Onyx Amulet", 179.6 * 151.5, 17),
        _unique("Mageblood", "Heavy Belt", 89.6 * 151.5, 81, variant="2 Flasks"),
        _unique("Uzaza's Valley", "Sapphire Ring", 39.9 * 151.5, 70),
    ]
}
UNIQUE_WEAPONS = {
    "lines": [
        _unique("The Golden Charlatan", "Lion Sword", 104.7 * 151.5, 38, links=6),
        _unique("The Golden Charlatan", "Lion Sword", 104 * 151.5, 7),
        _unique("Kingmaker", "Despot Axe", 30 * 151.5, 37),
        _unique("Soul Taker", "Siege Axe", 28 * 151.5, 74),
        _unique("Soul Taker", "Siege Axe", 35 * 151.5, 3, links=6),
        _unique("Varunastra", "Vaal Blade", 1.42 * 151.5, 4),
    ]
}


def _gem(name, variant, chaos, listings=50, count=None, days=7):
    """A SkillGem line. `variant` is poe.ninja's label: level, /quality, and c for corrupted, e.g. "21/20c"."""
    level, _, quality = variant.removesuffix("c").partition("/")
    slug = name.lower().replace(" ", "-").replace("'", "")
    d = {"id": abs(hash((name, variant))) % 10**6, "name": name, "variant": variant, "gemLevel": int(level),
         "detailsId": f"{slug}-{variant.replace('/', '-')}", "chaosValue": chaos,
         "divineValue": round(chaos / 151.5, 2), "listingCount": listings,
         "count": listings if count is None else count,
         "sparkLine": {"totalChange": 0, "data": [0] * days + [None] * (7 - days)},
         "icon": "https://web.poecdn.com/gen/image/x/" + name.replace(" ", "") + ".png"}
    if quality:
        d["gemQuality"] = int(quality)
    if variant.endswith("c"):
        d["corrupted"] = True
    return d


# Made-up prices in poe.ninja's documented shape.
SKILL_GEMS = {
    "lines": [
        _gem("Grace", "1", 1), _gem("Grace", "20", 10), _gem("Grace", "20/20", 20),
        _gem("Grace", "19/20c", 4), _gem("Grace", "20c", 6), _gem("Grace", "20/20c", 16),
        _gem("Grace", "21/20c", 200), _gem("Grace", "20/23c", 60), _gem("Grace", "21/23c", 900, listings=2),
        _gem("Vaal Grace", "20/20c", 40), _gem("Vaal Grace", "21/20c", 400),
        _gem("Haste", "20/20", 20), _gem("Haste", "21c", 95), _gem("Haste", "21/20c", 100),
        _gem("Convocation", "1/20", 5), _gem("Convocation", "20/20", 50),
        _gem("Convocation", "1/23c", 440), _gem("Convocation", "20/23c", 450),
        _gem("Arc", "1", 1), _gem("Arc", "20", 90), _gem("Arc", "20/20", 30), _gem("Arc", "20/20c", 50),
        _gem("Vaal Arc", "20/20c", 25), _gem("Arc of Surging", "20/20", 40), _gem("Arc of Surging", "20/20c", 35),
        _gem("Vaal Arc (Arc of Surging)", "21/20c", 700),
        _gem("Purity of Fire", "20/20", 15), _gem("Vaal Impurity of Fire", "20/20c", 10),
        _gem("Vaal Sacrifice Support", "1", 2), _gem("Vaal Sacrifice Support", "3/20", 100),
        _gem("Vaal Sacrifice Support", "4/20c", 2000), _gem("Sacrifice Support", "20/20", 50),
        _gem("Faster Attacks Support", "1", 1), _gem("Faster Attacks Support", "20", 5),
        _gem("Faster Attacks Support", "20/20", 12), _gem("Faster Attacks Support", "20/20c", 8),
        _gem("Faster Attacks Support", "21/20c", 30),
        _gem("Empower Support", "1", 30), _gem("Empower Support", "3", 100), _gem("Empower Support", "2c", 20),
        _gem("Empower Support", "3c", 80), _gem("Empower Support", "4c", 900),
        _gem("Eclipse Support", "1", 10000), _gem("Eclipse Support", "3/20", 13000), _gem("Eclipse Support", "3/20c", 6000),
        _gem("Eclipse Support", "3/23c", 6100, listings=11), _gem("Eclipse Support", "4/20c", 78000),
        _gem("Generosity Support", "1", 1), _gem("Generosity Support", "20", 680, listings=105, count=2, days=4),
        _gem("Greater Spell Echo Support", "1", 10000, listings=8), _gem("Greater Spell Echo Support", "3/20", 12510, listings=6),
        _gem("Lightning Tendrils", "1", 1), _gem("Lightning Tendrils", "20", 4),
        _gem("Brand New Support", "1", 1), _gem("Brand New Support", "20", 5),
        _gem("Awakened Empower Support", "1", 9000), _gem("Awakened Empower Support", "4", 30000, listings=3),
        _gem("Awakened Empower Support", "4c", 20000, listings=2), _gem("Awakened Empower Support", "5c", 200000, listings=1),
    ]
}

TEMPLES = {
    "lines": [
        {"id": 1, "name": "Doryani's Institute (Tier 3)", "baseType": "Chronicle of Atzoatl", "itemClass": 5,
         "detailsId": "doryanis-institute-tier-3-temple", "chaosValue": 12, "listingCount": 900},
    ]
}

# Kingsmarch rewards, poe.ninja exchange overviews for Covens on 2026-11-29 (trimmed).
TATTOOS = {
 "core": {"primary": "chaos", "secondary": "divine", "rates": {"divine": 0.008156}},
 "items": [
  {"id": "journey-tattoo-of-the-body", "name": "Journey Tattoo of the Body", "image": "/gen/image/x/journey-tattoo-of-the-body.png", "category": "x", "detailsId": "journey-tattoo-of-the-body"},
  {"id": "journey-tattoo-of-the-mind", "name": "Journey Tattoo of the Mind", "image": "/gen/image/x/journey-tattoo-of-the-mind.png", "category": "x", "detailsId": "journey-tattoo-of-the-mind"},
  {"id": "journey-tattoo-of-the-soul", "name": "Journey Tattoo of the Soul", "image": "/gen/image/x/journey-tattoo-of-the-soul.png", "category": "x", "detailsId": "journey-tattoo-of-the-soul"},
  {"id": "tattoo-of-the-arohongui-moonwarden", "name": "Tattoo of the Arohongui Moonwarden", "image": "/gen/image/x/tattoo-of-the-arohongui-moonwarden.png", "category": "x", "detailsId": "tattoo-of-the-arohongui-moonwarden"},
  {"id": "tattoo-of-the-arohongui-scout", "name": "Tattoo of the Arohongui Scout", "image": "/gen/image/x/tattoo-of-the-arohongui-scout.png", "category": "x", "detailsId": "tattoo-of-the-arohongui-scout"},
  {"id": "tattoo-of-the-arohongui-shaman", "name": "Tattoo of the Arohongui Shaman", "image": "/gen/image/x/tattoo-of-the-arohongui-shaman.png", "category": "x", "detailsId": "tattoo-of-the-arohongui-shaman"},
  {"id": "tattoo-of-the-arohongui-warmonger", "name": "Tattoo of the Arohongui Warmonger", "image": "/gen/image/x/tattoo-of-the-arohongui-warmonger.png", "category": "x", "detailsId": "tattoo-of-the-arohongui-warmonger"},
  {"id": "tattoo-of-the-arohongui-warrior", "name": "Tattoo of the Arohongui Warrior", "image": "/gen/image/x/tattoo-of-the-arohongui-warrior.png", "category": "x", "detailsId": "tattoo-of-the-arohongui-warrior"},
  {"id": "tattoo-of-the-hinekora-deathwarden", "name": "Tattoo of the Hinekora Deathwarden", "image": "/gen/image/x/tattoo-of-the-hinekora-deathwarden.png", "category": "x", "detailsId": "tattoo-of-the-hinekora-deathwarden"},
  {"id": "tattoo-of-the-hinekora-shaman", "name": "Tattoo of the Hinekora Shaman", "image": "/gen/image/x/tattoo-of-the-hinekora-shaman.png", "category": "x", "detailsId": "tattoo-of-the-hinekora-shaman"},
  {"id": "tattoo-of-the-hinekora-storyteller", "name": "Tattoo of the Hinekora Storyteller", "image": "/gen/image/x/tattoo-of-the-hinekora-storyteller.png", "category": "x", "detailsId": "tattoo-of-the-hinekora-storyteller"},
  {"id": "tattoo-of-the-hinekora-warmonger", "name": "Tattoo of the Hinekora Warmonger", "image": "/gen/image/x/tattoo-of-the-hinekora-warmonger.png", "category": "x", "detailsId": "tattoo-of-the-hinekora-warmonger"},
  {"id": "tattoo-of-the-hinekora-warrior", "name": "Tattoo of the Hinekora Warrior", "image": "/gen/image/x/tattoo-of-the-hinekora-warrior.png", "category": "x", "detailsId": "tattoo-of-the-hinekora-warrior"},
  {"id": "tattoo-of-the-kitava-blood-drinker", "name": "Tattoo of the Kitava Blood Drinker", "image": "/gen/image/x/tattoo-of-the-kitava-blood-drinker.png", "category": "x", "detailsId": "tattoo-of-the-kitava-blood-drinker"},
  {"id": "tattoo-of-the-kitava-heart-eater", "name": "Tattoo of the Kitava Heart Eater", "image": "/gen/image/x/tattoo-of-the-kitava-heart-eater.png", "category": "x", "detailsId": "tattoo-of-the-kitava-heart-eater"},
  {"id": "tattoo-of-the-kitava-rebel", "name": "Tattoo of the Kitava Rebel", "image": "/gen/image/x/tattoo-of-the-kitava-rebel.png", "category": "x", "detailsId": "tattoo-of-the-kitava-rebel"},
  {"id": "tattoo-of-the-kitava-shaman", "name": "Tattoo of the Kitava Shaman", "image": "/gen/image/x/tattoo-of-the-kitava-shaman.png", "category": "x", "detailsId": "tattoo-of-the-kitava-shaman"},
  {"id": "tattoo-of-the-kitava-warrior", "name": "Tattoo of the Kitava Warrior", "image": "/gen/image/x/tattoo-of-the-kitava-warrior.png", "category": "x", "detailsId": "tattoo-of-the-kitava-warrior"},
  {"id": "tattoo-of-the-ngamahu-firewalker", "name": "Tattoo of the Ngamahu Firewalker", "image": "/gen/image/x/tattoo-of-the-ngamahu-firewalker.png", "category": "x", "detailsId": "tattoo-of-the-ngamahu-firewalker"},
  {"id": "tattoo-of-the-ngamahu-shaman", "name": "Tattoo of the Ngamahu Shaman", "image": "/gen/image/x/tattoo-of-the-ngamahu-shaman.png", "category": "x", "detailsId": "tattoo-of-the-ngamahu-shaman"},
  {"id": "tattoo-of-the-ngamahu-warmonger", "name": "Tattoo of the Ngamahu Warmonger", "image": "/gen/image/x/tattoo-of-the-ngamahu-warmonger.png", "category": "x", "detailsId": "tattoo-of-the-ngamahu-warmonger"},
  {"id": "tattoo-of-the-ngamahu-warrior", "name": "Tattoo of the Ngamahu Warrior", "image": "/gen/image/x/tattoo-of-the-ngamahu-warrior.png", "category": "x", "detailsId": "tattoo-of-the-ngamahu-warrior"},
  {"id": "tattoo-of-the-ngamahu-woodcarver", "name": "Tattoo of the Ngamahu Woodcarver", "image": "/gen/image/x/tattoo-of-the-ngamahu-woodcarver.png", "category": "x", "detailsId": "tattoo-of-the-ngamahu-woodcarver"},
  {"id": "tattoo-of-the-ramako-archer", "name": "Tattoo of the Ramako Archer", "image": "/gen/image/x/tattoo-of-the-ramako-archer.png", "category": "x", "detailsId": "tattoo-of-the-ramako-archer"},
  {"id": "tattoo-of-the-ramako-fleetfoot", "name": "Tattoo of the Ramako Fleetfoot", "image": "/gen/image/x/tattoo-of-the-ramako-fleetfoot.png", "category": "x", "detailsId": "tattoo-of-the-ramako-fleetfoot"},
  {"id": "tattoo-of-the-ramako-scout", "name": "Tattoo of the Ramako Scout", "image": "/gen/image/x/tattoo-of-the-ramako-scout.png", "category": "x", "detailsId": "tattoo-of-the-ramako-scout"},
  {"id": "tattoo-of-the-ramako-shaman", "name": "Tattoo of the Ramako Shaman", "image": "/gen/image/x/tattoo-of-the-ramako-shaman.png", "category": "x", "detailsId": "tattoo-of-the-ramako-shaman"},
  {"id": "tattoo-of-the-ramako-sniper", "name": "Tattoo of the Ramako Sniper", "image": "/gen/image/x/tattoo-of-the-ramako-sniper.png", "category": "x", "detailsId": "tattoo-of-the-ramako-sniper"},
  {"id": "tattoo-of-the-rongokurai-brute", "name": "Tattoo of the Rongokurai Brute", "image": "/gen/image/x/tattoo-of-the-rongokurai-brute.png", "category": "x", "detailsId": "tattoo-of-the-rongokurai-brute"},
  {"id": "tattoo-of-the-rongokurai-goliath", "name": "Tattoo of the Rongokurai Goliath", "image": "/gen/image/x/tattoo-of-the-rongokurai-goliath.png", "category": "x", "detailsId": "tattoo-of-the-rongokurai-goliath"},
  {"id": "tattoo-of-the-rongokurai-guard", "name": "Tattoo of the Rongokurai Guard", "image": "/gen/image/x/tattoo-of-the-rongokurai-guard.png", "category": "x", "detailsId": "tattoo-of-the-rongokurai-guard"},
  {"id": "tattoo-of-the-rongokurai-turtle", "name": "Tattoo of the Rongokurai Turtle", "image": "/gen/image/x/tattoo-of-the-rongokurai-turtle.png", "category": "x", "detailsId": "tattoo-of-the-rongokurai-turtle"},
  {"id": "tattoo-of-the-rongokurai-warrior", "name": "Tattoo of the Rongokurai Warrior", "image": "/gen/image/x/tattoo-of-the-rongokurai-warrior.png", "category": "x", "detailsId": "tattoo-of-the-rongokurai-warrior"},
  {"id": "tattoo-of-the-tasalio-bladedancer", "name": "Tattoo of the Tasalio Bladedancer", "image": "/gen/image/x/tattoo-of-the-tasalio-bladedancer.png", "category": "x", "detailsId": "tattoo-of-the-tasalio-bladedancer"},
  {"id": "tattoo-of-the-tasalio-scout", "name": "Tattoo of the Tasalio Scout", "image": "/gen/image/x/tattoo-of-the-tasalio-scout.png", "category": "x", "detailsId": "tattoo-of-the-tasalio-scout"},
  {"id": "tattoo-of-the-tasalio-shaman", "name": "Tattoo of the Tasalio Shaman", "image": "/gen/image/x/tattoo-of-the-tasalio-shaman.png", "category": "x", "detailsId": "tattoo-of-the-tasalio-shaman"},
  {"id": "tattoo-of-the-tasalio-tideshifter", "name": "Tattoo of the Tasalio Tideshifter", "image": "/gen/image/x/tattoo-of-the-tasalio-tideshifter.png", "category": "x", "detailsId": "tattoo-of-the-tasalio-tideshifter"},
  {"id": "tattoo-of-the-tasalio-warrior", "name": "Tattoo of the Tasalio Warrior", "image": "/gen/image/x/tattoo-of-the-tasalio-warrior.png", "category": "x", "detailsId": "tattoo-of-the-tasalio-warrior"},
  {"id": "tattoo-of-the-tawhoa-herbalist", "name": "Tattoo of the Tawhoa Herbalist", "image": "/gen/image/x/tattoo-of-the-tawhoa-herbalist.png", "category": "x", "detailsId": "tattoo-of-the-tawhoa-herbalist"},
  {"id": "tattoo-of-the-tawhoa-naturalist", "name": "Tattoo of the Tawhoa Naturalist", "image": "/gen/image/x/tattoo-of-the-tawhoa-naturalist.png", "category": "x", "detailsId": "tattoo-of-the-tawhoa-naturalist"},
  {"id": "tattoo-of-the-tawhoa-scout", "name": "Tattoo of the Tawhoa Scout", "image": "/gen/image/x/tattoo-of-the-tawhoa-scout.png", "category": "x", "detailsId": "tattoo-of-the-tawhoa-scout"},
  {"id": "tattoo-of-the-tawhoa-shaman", "name": "Tattoo of the Tawhoa Shaman", "image": "/gen/image/x/tattoo-of-the-tawhoa-shaman.png", "category": "x", "detailsId": "tattoo-of-the-tawhoa-shaman"},
  {"id": "tattoo-of-the-tawhoa-warrior", "name": "Tattoo of the Tawhoa Warrior", "image": "/gen/image/x/tattoo-of-the-tawhoa-warrior.png", "category": "x", "detailsId": "tattoo-of-the-tawhoa-warrior"},
  {"id": "tattoo-of-the-tukohama-brawler", "name": "Tattoo of the Tukohama Brawler", "image": "/gen/image/x/tattoo-of-the-tukohama-brawler.png", "category": "x", "detailsId": "tattoo-of-the-tukohama-brawler"},
  {"id": "tattoo-of-the-tukohama-shaman", "name": "Tattoo of the Tukohama Shaman", "image": "/gen/image/x/tattoo-of-the-tukohama-shaman.png", "category": "x", "detailsId": "tattoo-of-the-tukohama-shaman"},
  {"id": "tattoo-of-the-tukohama-warcaller", "name": "Tattoo of the Tukohama Warcaller", "image": "/gen/image/x/tattoo-of-the-tukohama-warcaller.png", "category": "x", "detailsId": "tattoo-of-the-tukohama-warcaller"},
  {"id": "tattoo-of-the-tukohama-warmonger", "name": "Tattoo of the Tukohama Warmonger", "image": "/gen/image/x/tattoo-of-the-tukohama-warmonger.png", "category": "x", "detailsId": "tattoo-of-the-tukohama-warmonger"},
  {"id": "tattoo-of-the-tukohama-warrior", "name": "Tattoo of the Tukohama Warrior", "image": "/gen/image/x/tattoo-of-the-tukohama-warrior.png", "category": "x", "detailsId": "tattoo-of-the-tukohama-warrior"},
  {"id": "tattoo-of-the-valako-scout", "name": "Tattoo of the Valako Scout", "image": "/gen/image/x/tattoo-of-the-valako-scout.png", "category": "x", "detailsId": "tattoo-of-the-valako-scout"},
  {"id": "tattoo-of-the-valako-shaman", "name": "Tattoo of the Valako Shaman", "image": "/gen/image/x/tattoo-of-the-valako-shaman.png", "category": "x", "detailsId": "tattoo-of-the-valako-shaman"},
  {"id": "tattoo-of-the-valako-shieldbearer", "name": "Tattoo of the Valako Shieldbearer", "image": "/gen/image/x/tattoo-of-the-valako-shieldbearer.png", "category": "x", "detailsId": "tattoo-of-the-valako-shieldbearer"},
  {"id": "tattoo-of-the-valako-stormrider", "name": "Tattoo of the Valako Stormrider", "image": "/gen/image/x/tattoo-of-the-valako-stormrider.png", "category": "x", "detailsId": "tattoo-of-the-valako-stormrider"},
  {"id": "tattoo-of-the-valako-warrior", "name": "Tattoo of the Valako Warrior", "image": "/gen/image/x/tattoo-of-the-valako-warrior.png", "category": "x", "detailsId": "tattoo-of-the-valako-warrior"},
 ],
 "lines": [
  {"id": "journey-tattoo-of-the-body", "primaryValue": 124.4, "volumePrimaryValue": 228},
  {"id": "journey-tattoo-of-the-mind", "primaryValue": 2218, "volumePrimaryValue": 4067},
  {"id": "journey-tattoo-of-the-soul", "primaryValue": 221, "volumePrimaryValue": 405},
  {"id": "tattoo-of-the-arohongui-moonwarden", "primaryValue": 67.5, "volumePrimaryValue": 25216},
  {"id": "tattoo-of-the-arohongui-scout", "primaryValue": 65.2, "volumePrimaryValue": 21327},
  {"id": "tattoo-of-the-arohongui-shaman", "primaryValue": 1895, "volumePrimaryValue": 538129},
  {"id": "tattoo-of-the-arohongui-warmonger", "primaryValue": 41.7, "volumePrimaryValue": 6475},
  {"id": "tattoo-of-the-arohongui-warrior", "primaryValue": 65.5, "volumePrimaryValue": 23694},
  {"id": "tattoo-of-the-hinekora-deathwarden", "primaryValue": 2.6, "volumePrimaryValue": 1017},
  {"id": "tattoo-of-the-hinekora-shaman", "primaryValue": 2.6, "volumePrimaryValue": 1210},
  {"id": "tattoo-of-the-hinekora-storyteller", "primaryValue": 18.6, "volumePrimaryValue": 4246},
  {"id": "tattoo-of-the-hinekora-warmonger", "primaryValue": 5.8, "volumePrimaryValue": 834},
  {"id": "tattoo-of-the-hinekora-warrior", "primaryValue": 39.2, "volumePrimaryValue": 45539},
  {"id": "tattoo-of-the-kitava-blood-drinker", "primaryValue": 1, "volumePrimaryValue": 79},
  {"id": "tattoo-of-the-kitava-heart-eater", "primaryValue": 1.6, "volumePrimaryValue": 97},
  {"id": "tattoo-of-the-kitava-rebel", "primaryValue": 1.8, "volumePrimaryValue": 280},
  {"id": "tattoo-of-the-kitava-shaman", "primaryValue": 11.7, "volumePrimaryValue": 842},
  {"id": "tattoo-of-the-kitava-warrior", "primaryValue": 6.3, "volumePrimaryValue": 1803},
  {"id": "tattoo-of-the-ngamahu-firewalker", "primaryValue": 128.9, "volumePrimaryValue": 56228},
  {"id": "tattoo-of-the-ngamahu-shaman", "primaryValue": 16, "volumePrimaryValue": 4702},
  {"id": "tattoo-of-the-ngamahu-warmonger", "primaryValue": 138.8, "volumePrimaryValue": 11404},
  {"id": "tattoo-of-the-ngamahu-warrior", "primaryValue": 17.3, "volumePrimaryValue": 5364},
  {"id": "tattoo-of-the-ngamahu-woodcarver", "primaryValue": 16.5, "volumePrimaryValue": 828},
  {"id": "tattoo-of-the-ramako-archer", "primaryValue": 33.2, "volumePrimaryValue": 14260},
  {"id": "tattoo-of-the-ramako-fleetfoot", "primaryValue": 68.4, "volumePrimaryValue": 5885},
  {"id": "tattoo-of-the-ramako-scout", "primaryValue": 21.3, "volumePrimaryValue": 7166},
  {"id": "tattoo-of-the-ramako-shaman", "primaryValue": 171.9, "volumePrimaryValue": 14269},
  {"id": "tattoo-of-the-ramako-sniper", "primaryValue": 171.6, "volumePrimaryValue": 69198},
  {"id": "tattoo-of-the-rongokurai-brute", "primaryValue": 1.2, "volumePrimaryValue": 143},
  {"id": "tattoo-of-the-rongokurai-goliath", "primaryValue": 1.1, "volumePrimaryValue": 124},
  {"id": "tattoo-of-the-rongokurai-guard", "primaryValue": 2, "volumePrimaryValue": 30},
  {"id": "tattoo-of-the-rongokurai-turtle", "primaryValue": 36.1, "volumePrimaryValue": 6702},
  {"id": "tattoo-of-the-rongokurai-warrior", "primaryValue": 4.1, "volumePrimaryValue": 1036},
  {"id": "tattoo-of-the-tasalio-bladedancer", "primaryValue": 1.4, "volumePrimaryValue": 252},
  {"id": "tattoo-of-the-tasalio-scout", "primaryValue": 15.4, "volumePrimaryValue": 1397},
  {"id": "tattoo-of-the-tasalio-shaman", "primaryValue": 1.4, "volumePrimaryValue": 511},
  {"id": "tattoo-of-the-tasalio-tideshifter", "primaryValue": 7.4, "volumePrimaryValue": 2994},
  {"id": "tattoo-of-the-tasalio-warrior", "primaryValue": 5, "volumePrimaryValue": 273},
  {"id": "tattoo-of-the-tawhoa-herbalist", "primaryValue": 8.4, "volumePrimaryValue": 562},
  {"id": "tattoo-of-the-tawhoa-naturalist", "primaryValue": 3.9, "volumePrimaryValue": 406},
  {"id": "tattoo-of-the-tawhoa-scout", "primaryValue": 1.9, "volumePrimaryValue": 201},
  {"id": "tattoo-of-the-tawhoa-shaman", "primaryValue": 9.5, "volumePrimaryValue": 1409},
  {"id": "tattoo-of-the-tawhoa-warrior", "primaryValue": 2.2, "volumePrimaryValue": 1085},
  {"id": "tattoo-of-the-tukohama-brawler", "primaryValue": 1.2, "volumePrimaryValue": 133},
  {"id": "tattoo-of-the-tukohama-shaman", "primaryValue": 10.7, "volumePrimaryValue": 3943},
  {"id": "tattoo-of-the-tukohama-warcaller", "primaryValue": 28.7, "volumePrimaryValue": 2340},
  {"id": "tattoo-of-the-tukohama-warmonger", "primaryValue": 6.6, "volumePrimaryValue": 275},
  {"id": "tattoo-of-the-tukohama-warrior", "primaryValue": 1.3, "volumePrimaryValue": 149},
  {"id": "tattoo-of-the-valako-scout", "primaryValue": 19.3, "volumePrimaryValue": 18241},
  {"id": "tattoo-of-the-valako-shaman", "primaryValue": 17.9, "volumePrimaryValue": 2442},
  {"id": "tattoo-of-the-valako-shieldbearer", "primaryValue": 618.6, "volumePrimaryValue": 72587},
  {"id": "tattoo-of-the-valako-stormrider", "primaryValue": 19.5, "volumePrimaryValue": 18931},
  {"id": "tattoo-of-the-valako-warrior", "primaryValue": 19.2, "volumePrimaryValue": 18237},
 ],
}

RUNEGRAFTS = {
 "core": {"primary": "chaos", "secondary": "divine", "rates": {"divine": 0.008156}},
 "items": [
  {"id": "runegraft-of-bellows", "name": "Runegraft of Bellows", "image": "/gen/image/x/runegraft-of-bellows.png", "category": "x", "detailsId": "runegraft-of-bellows"},
  {"id": "runegraft-of-blasphemy", "name": "Runegraft of Blasphemy", "image": "/gen/image/x/runegraft-of-blasphemy.png", "category": "x", "detailsId": "runegraft-of-blasphemy"},
  {"id": "runegraft-of-connection", "name": "Runegraft of Connection", "image": "/gen/image/x/runegraft-of-connection.png", "category": "x", "detailsId": "runegraft-of-connection"},
  {"id": "runegraft-of-consecration", "name": "Runegraft of Consecration", "image": "/gen/image/x/runegraft-of-consecration.png", "category": "x", "detailsId": "runegraft-of-consecration"},
  {"id": "runegraft-of-fury", "name": "Runegraft of Fury", "image": "/gen/image/x/runegraft-of-fury.png", "category": "x", "detailsId": "runegraft-of-fury"},
  {"id": "runegraft-of-gemcraft", "name": "Runegraft of Gemcraft", "image": "/gen/image/x/runegraft-of-gemcraft.png", "category": "x", "detailsId": "runegraft-of-gemcraft"},
  {"id": "runegraft-of-loyalty", "name": "Runegraft of Loyalty", "image": "/gen/image/x/runegraft-of-loyalty.png", "category": "x", "detailsId": "runegraft-of-loyalty"},
  {"id": "runegraft-of-quaffing", "name": "Runegraft of Quaffing", "image": "/gen/image/x/runegraft-of-quaffing.png", "category": "x", "detailsId": "runegraft-of-quaffing"},
  {"id": "runegraft-of-rallying", "name": "Runegraft of Rallying", "image": "/gen/image/x/runegraft-of-rallying.png", "category": "x", "detailsId": "runegraft-of-rallying"},
  {"id": "runegraft-of-refraction", "name": "Runegraft of Refraction", "image": "/gen/image/x/runegraft-of-refraction.png", "category": "x", "detailsId": "runegraft-of-refraction"},
  {"id": "runegraft-of-restitching", "name": "Runegraft of Restitching", "image": "/gen/image/x/runegraft-of-restitching.png", "category": "x", "detailsId": "runegraft-of-restitching"},
  {"id": "runegraft-of-resurgence", "name": "Runegraft of Resurgence", "image": "/gen/image/x/runegraft-of-resurgence.png", "category": "x", "detailsId": "runegraft-of-resurgence"},
  {"id": "runegraft-of-rotblood", "name": "Runegraft of Rotblood", "image": "/gen/image/x/runegraft-of-rotblood.png", "category": "x", "detailsId": "runegraft-of-rotblood"},
  {"id": "runegraft-of-stability", "name": "Runegraft of Stability", "image": "/gen/image/x/runegraft-of-stability.png", "category": "x", "detailsId": "runegraft-of-stability"},
  {"id": "runegraft-of-suffering", "name": "Runegraft of Suffering", "image": "/gen/image/x/runegraft-of-suffering.png", "category": "x", "detailsId": "runegraft-of-suffering"},
  {"id": "runegraft-of-time", "name": "Runegraft of Time", "image": "/gen/image/x/runegraft-of-time.png", "category": "x", "detailsId": "runegraft-of-time"},
  {"id": "runegraft-of-treachery", "name": "Runegraft of Treachery", "image": "/gen/image/x/runegraft-of-treachery.png", "category": "x", "detailsId": "runegraft-of-treachery"},
  {"id": "runegraft-of-the-agile", "name": "Runegraft of the Agile", "image": "/gen/image/x/runegraft-of-the-agile.png", "category": "x", "detailsId": "runegraft-of-the-agile"},
  {"id": "runegraft-of-the-angler", "name": "Runegraft of the Angler", "image": "/gen/image/x/runegraft-of-the-angler.png", "category": "x", "detailsId": "runegraft-of-the-angler"},
  {"id": "runegraft-of-the-bound", "name": "Runegraft of the Bound", "image": "/gen/image/x/runegraft-of-the-bound.png", "category": "x", "detailsId": "runegraft-of-the-bound"},
  {"id": "runegraft-of-the-combatant", "name": "Runegraft of the Combatant", "image": "/gen/image/x/runegraft-of-the-combatant.png", "category": "x", "detailsId": "runegraft-of-the-combatant"},
  {"id": "runegraft-of-the-fortress", "name": "Runegraft of the Fortress", "image": "/gen/image/x/runegraft-of-the-fortress.png", "category": "x", "detailsId": "runegraft-of-the-fortress"},
  {"id": "runegraft-of-the-imbued", "name": "Runegraft of the Imbued", "image": "/gen/image/x/runegraft-of-the-imbued.png", "category": "x", "detailsId": "runegraft-of-the-imbued"},
  {"id": "runegraft-of-the-jeweller", "name": "Runegraft of the Jeweller", "image": "/gen/image/x/runegraft-of-the-jeweller.png", "category": "x", "detailsId": "runegraft-of-the-jeweller"},
  {"id": "runegraft-of-the-novamark", "name": "Runegraft of the Novamark", "image": "/gen/image/x/runegraft-of-the-novamark.png", "category": "x", "detailsId": "runegraft-of-the-novamark"},
  {"id": "runegraft-of-the-river", "name": "Runegraft of the River", "image": "/gen/image/x/runegraft-of-the-river.png", "category": "x", "detailsId": "runegraft-of-the-river"},
  {"id": "runegraft-of-the-sinistral", "name": "Runegraft of the Sinistral", "image": "/gen/image/x/runegraft-of-the-sinistral.png", "category": "x", "detailsId": "runegraft-of-the-sinistral"},
  {"id": "runegraft-of-the-soulwick", "name": "Runegraft of the Soulwick", "image": "/gen/image/x/runegraft-of-the-soulwick.png", "category": "x", "detailsId": "runegraft-of-the-soulwick"},
  {"id": "runegraft-of-the-spellbound", "name": "Runegraft of the Spellbound", "image": "/gen/image/x/runegraft-of-the-spellbound.png", "category": "x", "detailsId": "runegraft-of-the-spellbound"},
  {"id": "runegraft-of-the-warp", "name": "Runegraft of the Warp", "image": "/gen/image/x/runegraft-of-the-warp.png", "category": "x", "detailsId": "runegraft-of-the-warp"},
  {"id": "runegraft-of-the-witchmark", "name": "Runegraft of the Witchmark", "image": "/gen/image/x/runegraft-of-the-witchmark.png", "category": "x", "detailsId": "runegraft-of-the-witchmark"},
 ],
 "lines": [
  {"id": "runegraft-of-bellows", "primaryValue": 54.3, "volumePrimaryValue": 9656},
  {"id": "runegraft-of-blasphemy", "primaryValue": 54.6, "volumePrimaryValue": 22960},
  {"id": "runegraft-of-connection", "primaryValue": 55.5, "volumePrimaryValue": 24224},
  {"id": "runegraft-of-consecration", "primaryValue": 52.9, "volumePrimaryValue": 6332},
  {"id": "runegraft-of-fury", "primaryValue": 52.7, "volumePrimaryValue": 509},
  {"id": "runegraft-of-gemcraft", "primaryValue": 65.9, "volumePrimaryValue": 2076},
  {"id": "runegraft-of-loyalty", "primaryValue": 51.6, "volumePrimaryValue": 14232},
  {"id": "runegraft-of-quaffing", "primaryValue": 52.8, "volumePrimaryValue": 11034},
  {"id": "runegraft-of-rallying", "primaryValue": 49.2, "volumePrimaryValue": 2928},
  {"id": "runegraft-of-refraction", "primaryValue": 54.9, "volumePrimaryValue": 8384},
  {"id": "runegraft-of-restitching", "primaryValue": 54.1, "volumePrimaryValue": 9469},
  {"id": "runegraft-of-resurgence", "primaryValue": 53.7, "volumePrimaryValue": 15646},
  {"id": "runegraft-of-rotblood", "primaryValue": 66.7, "volumePrimaryValue": 1289},
  {"id": "runegraft-of-stability", "primaryValue": 63.4, "volumePrimaryValue": 686},
  {"id": "runegraft-of-suffering", "primaryValue": 55, "volumePrimaryValue": 7444},
  {"id": "runegraft-of-time", "primaryValue": 55.4, "volumePrimaryValue": 7603},
  {"id": "runegraft-of-treachery", "primaryValue": 59.2, "volumePrimaryValue": 18877},
  {"id": "runegraft-of-the-agile", "primaryValue": 55, "volumePrimaryValue": 7996},
  {"id": "runegraft-of-the-angler", "primaryValue": 429.1, "volumePrimaryValue": 286},
  {"id": "runegraft-of-the-bound", "primaryValue": 55.2, "volumePrimaryValue": 8079},
  {"id": "runegraft-of-the-combatant", "primaryValue": 57.9, "volumePrimaryValue": 9880},
  {"id": "runegraft-of-the-fortress", "primaryValue": 897.4, "volumePrimaryValue": 108880},
  {"id": "runegraft-of-the-imbued", "primaryValue": 54.3, "volumePrimaryValue": 11656},
  {"id": "runegraft-of-the-jeweller", "primaryValue": 59, "volumePrimaryValue": 10850},
  {"id": "runegraft-of-the-novamark", "primaryValue": 52.4, "volumePrimaryValue": 15352},
  {"id": "runegraft-of-the-river", "primaryValue": 58.4, "volumePrimaryValue": 10127},
  {"id": "runegraft-of-the-sinistral", "primaryValue": 58.2, "volumePrimaryValue": 12764},
  {"id": "runegraft-of-the-soulwick", "primaryValue": 59.6, "volumePrimaryValue": 825},
  {"id": "runegraft-of-the-spellbound", "primaryValue": 53.3, "volumePrimaryValue": 7198},
  {"id": "runegraft-of-the-warp", "primaryValue": 6612, "volumePrimaryValue": 517938},
  {"id": "runegraft-of-the-witchmark", "primaryValue": 52.2, "volumePrimaryValue": 3644},
 ],
}
