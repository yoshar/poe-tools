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
    "items": [{"id": "divine", "name": "Divine Orb", "category": "Currency", "detailsId": "divine-orb"}],
    "lines": [{"id": "divine", "primaryValue": 151.5, "volumePrimaryValue": 9000000}],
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
