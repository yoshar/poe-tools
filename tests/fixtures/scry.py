"""poedb and wraeclast.cards answers, cut down to a few maps and cards but in the real shape."""
import html

import httpx

CARDS = {  # name: (stack size, reward html)
    "The Doctor": (8, '<span class="uniqueitem">Headhunter</span>'),
    "Brush, Paint and Palette": (4, '<span class="gemitem">Level 1 Gem</span><br><span class="corrupted">Corrupted</span>'),
    "Rebirth and Renewal": (7, "Simplex Amulet"),
    "Rain of Chaos": (8, "Chaos Orb"),
    "The Mayor": (5, "Boss reward"),
    "Brother's Gift": (1, "5x Divine Orb"),
    "Three Faces in the Dark": (7, "3x Vaal Orb"),
    "House of Mirrors": (9, "Mirror of Kalandra"),
    "Emperor's Luck": (5, "5x Currency"),
}
DISABLED = {"Her Mask": (4, "Disabled")}
MAPS = {
    "Burial Chambers": ["The Doctor", "Rebirth and Renewal", "Her Mask"],
    "Phantasmagoria": ["Brush, Paint and Palette", "The Mayor"],
    "Citadel": ["The Doctor"],
    "Cortex": ["The Doctor"],
}
POPUPS = {
    "Citadel": "Tier: 16 0/5 Atlas Skill Points from Nightmare Maps Boss Fights: Nightmare of Uhtred",
    "Cortex": "Bonus: Complete this map 0/10 Atlas Skill Points from Unique Maps",
}


def _card(name, tier=""):
    return f'<a class="divination DivinationCard" data-hover="x" href="{name.replace(" ", "_")}">{html.escape(name)}</a>{tier}'


def _box(name, stack, reward):
    return (f'<div class="col"><div class="d-flex"><div><a class="divination DivinationCard" href="x"><img src="i.webp"></a></div><div>'
            f'{_card(name)}<div><div class="property">Stack Size: <span>1 / {stack}</span></div>'
            f'<div class="explicitMod">{reward}</div></div></div></div></div>')


def cards_page(maps=MAPS, filler=70):
    """`filler` maps without a listed card keep the page above the "is this complete?" limit."""
    all_maps = maps | {f"Filler {i}": ["Rain of Chaos"] for i in range(filler)}
    rows = "".join(
        f'<tr><td><a class="WorldAreas" href="{m.replace(" ", "_")}">{m}</a></td><td>'
        + " · ".join(_card(c, " (tier 7+)" if c == "The Doctor" else "") for c in cards) + "</td></tr>"
        for m, cards in all_maps.items()
    )
    return (
        '<html><body></p><div id="DivinationCardsItem">' + "".join(_box(n, *c) for n, c in CARDS.items()) + "</div>"
        '<div id="DisabledItem">' + "".join(_box(n, *c) for n, c in DISABLED.items()) + "</div>"
        f'<div id="Areas"><table><thead><tr><th>Area</th><th>Cards</th></tr></thead><tbody>{rows}</tbody></table></div></body></html>'
    )


def poedb_transport(maps=MAPS, filler=70, calls=None):
    def handler(request):
        page = request.url.path.removeprefix("/us/")
        if calls is not None:
            calls.append(page)
        if page == "Divination_Cards":
            return httpx.Response(200, text=cards_page(maps, filler))
        popup = POPUPS.get(page.replace("_", " "), "Tier: 6 Bonus: Kill boss of rare version of this map")
        return httpx.Response(200, text=f'<div class="newItemPopup NormalItemPopup ">{popup}</div>')

    return httpx.MockTransport(handler)


def league(id_, name, historical, counts, generated_at="2026-11-01T00:00:00Z"):
    return {"id": id_, "name": name, "historical": historical, "generated_at": generated_at, "counts": counts}


# Rebirth and Renewal became very rare in Covens, and Her Mask was disabled.
LEAGUES = [
    league("a", "Allflame", True, {"Rain of Chaos": 34000, "The Doctor": 80, "Rebirth and Renewal": 900,
                                   "Brush, Paint and Palette": 4000, "Her Mask": 6000, "Other": 955020}),
    league("c", "Covens", False, {"Rain of Chaos": 34000, "The Doctor": 70, "Rebirth and Renewal": 16,
                                  "Brush, Paint and Palette": 4100, "Other": 961814}, "2026-12-24T02:39:19Z"),
]


def wraeclast_transport(leagues=LEAGUES, calls=None):
    def handler(request):
        path = request.url.path
        if calls is not None:
            calls.append(path)
        if path == "/data/drop-rates/index.json":
            listed = [{k: v for k, v in lg.items() if k != "counts"} | {"url": f"/data/drop-rates/poe1/{lg['id']}.json"} for lg in leagues]
            return httpx.Response(200, json={"games": {"poe1": {"leagues": listed}, "poe2": {"leagues": []}}})
        lg = next((lg for lg in leagues if path.endswith(f"/{lg['id']}.json")), None)
        if lg is None:
            return httpx.Response(404)
        return httpx.Response(200, json={"cards": [{"name": n, "count": c} for n, c in lg["counts"].items()]})

    return httpx.MockTransport(handler)
