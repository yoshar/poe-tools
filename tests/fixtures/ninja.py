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
