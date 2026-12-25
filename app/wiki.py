"""The PoE Wiki's game data, read through its data query API.

Docs: https://www.poewiki.net/wiki/Path_of_Exile_Wiki:Data_query_API. Item data comes from the item tables (Cargo).
Drop tiers and weights aren't in any table, only in tables written on wiki pages, so those are read from the page's
source text through the same API. Each reader returns {key: fields} for one of a patch's lists; app/wiki_sync.py
merges them into the patch.
"""
import html
import re

import httpx

from .config import settings

T0_PAGE = "Guide:Analysis of unique item tiers"

# Hidden attribute tags on the items decide which port gives them (Kingsmarch page).
PORT_TAGS = {
    "dex_runegraft": "Riben Fell",
    "int_runegraft": "Pondium",
    "str_runegraft": "Kalguur",
    "str_tattoo": "Ngakanu",
    "dex_tattoo": "Te Onui",
    "int_tattoo": "Moti Aro",
}
# The wiki gives no number for these, only that they are rarer than everything else.
GUESSED_WEIGHTS = {
    "Runegraft of the Angler": (0.5, "Weight is a guess: the wiki only says under 0.1%"),
    "Journey Tattoo": (0.1, "Weight is a guess: the wiki only says Journey tattoos are much rarer"),
}
NO_WEIGHT_NOTE = "The wiki has no drop weight for this yet, so it's left out"
# The wiki's item class ids, where the site words them differently.
ITEM_CLASSES = {"Rune Dagger": "Dagger", "Warstaff": "Staff", "FishingRod": "Fishing Rod"}


class WikiError(Exception):
    pass


class WikiClient:
    def __init__(self, transport: httpx.BaseTransport | None = None):
        self._http = httpx.Client(
            base_url=settings.wiki_base_url,
            headers={"User-Agent": settings.ninja_user_agent, "Accept": "application/json"},
            timeout=60,
            transport=transport,
        )

    def close(self) -> None:
        self._http.close()

    def _get(self, **params) -> dict:
        r = self._http.get("/w/api.php", params={"format": "json", **params})
        if r.status_code == 403:
            raise WikiError("the wiki's firewall refused this computer (403)")
        r.raise_for_status()
        try:
            data = r.json()
        except ValueError:
            raise WikiError("the wiki answered with a web page instead of data, probably its bot check") from None
        if "error" in data:
            raise WikiError(f"the wiki refused a query: {data['error'].get('info')}")
        return data

    def items(self, where: str) -> list[dict]:
        """Rows of the wiki's items table, with the fields the site uses."""
        fields = {"name": "name", "base_item": "base_item", "class_id": "class_id", "tags": "tags", "description": "description"}
        limit, out = 500, []
        while True:
            data = self._get(
                action="cargoquery",
                tables="items",
                fields=",".join(f"items.{f}={alias}" for f, alias in fields.items()),
                where=where,
                order_by="items.name",
                limit=limit,
                offset=len(out),
            )
            rows = [
                # Cargo shows an alias's underscores as spaces, and escapes values for HTML.
                {k.replace(" ", "_"): html.unescape(v or "") for k, v in row["title"].items()}
                for row in data["cargoquery"]
            ]
            out += rows
            if len(rows) < limit:
                return out

    def page(self, title: str) -> str:
        """A page's source text."""
        data = self._get(
            action="query", prop="revisions", rvprop="content", rvslots="main", redirects=1, formatversion=2, titles=title
        )
        try:
            text = data["query"]["pages"][0]["revisions"][0]["slots"]["main"]["content"]
        except (KeyError, IndexError):
            raise WikiError(f"the wiki has no page called {title}") from None
        return re.sub(r"<!--.*?-->", "", text, flags=re.S)


def plain_text(wikitext: str) -> str:
    """ "[[Life Flask|Flasks]]<br>..." as the game shows it."""
    text = re.sub(r"<br\s*/?>", "\n", wikitext)
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", text)
    return re.sub(r"<[^>]+>", "", text).strip()


# ------------------------------------------------------------------- lists


def garish_outcomes(client: WikiClient) -> dict[str, dict]:
    """Unique jewels that can drop anywhere: what The Garish Power can turn into."""
    rows = client.items(
        "items.rarity_id='unique' AND items.class_id='Jewel' AND items.drop_enabled=1 AND items.is_drop_restricted=0"
    )
    return {r["name"]: {"base_type": r["base_item"]} for r in rows}


def t0_names(page: str) -> list[str]:
    """Uniques whose newest tier is 0. Each table has one column per range of game versions, newest last."""
    names = []
    for table in re.findall(r"^\{\|.*?^\|\}", page, flags=re.M | re.S):
        columns: list[str] = []
        for row in re.split(r"^\|-.*$", table, flags=re.M):
            row = row.strip()
            if row.startswith("!"):
                columns = [c.strip() for c in row[1:].split("!!")]
                continue
            if not columns or columns[0] != "Unique" or not row.startswith("| [["):
                continue
            newest = len(columns) - 1 - (columns[-1] == "Notes")
            cells = [c.strip() for c in re.split(r"\|\||\n\|", re.sub(r"\[\[([^\]|]*)[^\]]*\]\]", r"\1", row[1:]))]
            if newest < len(cells) and re.match(r"(<[^>]+>)?0", cells[newest]):
                names.append(cells[0])
    return names


def t0_uniques(client: WikiClient) -> dict[str, dict]:
    names = t0_names(client.page(T0_PAGE))
    if not names:
        raise WikiError(f"no tier 0 uniques found on {T0_PAGE}; its tables have probably changed")
    quoted = ",".join('"' + n.replace("\\", "").replace('"', "") + '"' for n in names)
    known = {r["name"]: r for r in client.items(f"items.rarity_id='unique' AND items.name IN ({quoted})")}
    out = {}
    for name in names:
        row = known.get(name, {"base_item": "", "class_id": ""})
        out[name] = {
            "base_type": row["base_item"],
            "item_class": ITEM_CLASSES.get(row["class_id"], row["class_id"]),
        }
    return out


def runegraft_weights(page: str) -> dict[str, float]:
    """The "Relative runegraft tiers" table: a column per tier, with the weight in the second heading row."""
    start = page.find("Relative runegraft tiers")
    if start < 0:
        raise WikiError("the runegraft weights table is gone from the Runegraft page")
    weights: list[float | None] = []
    out = {}
    for row in re.split(r"^\|-.*$", page[start : page.find("\n|}", start)], flags=re.M):
        row = row.strip()
        if row.startswith("!"):
            cells = [c.strip() for c in row[1:].split("!!")]
            if all(re.fullmatch(r"[\d.]+|\?", c) for c in cells):
                weights = [None if c == "?" else float(c) for c in cells]
        elif row.startswith("|") and weights:
            for weight, cell in zip(weights, row[1:].split("||")):
                if (m := re.search(r"\{\{il\|([^}|]+)", cell)) and weight is not None:
                    out[m[1].strip()] = weight
    return out


def tattoo_weights(page: str) -> dict[str, float]:
    """The "Table of tattoos": each cell is a tattoo with its weight under it."""
    found = re.findall(r"\{\{il\|((?:Journey )?Tattoo of [^}|]+)[^}]*\}\}\s*<br>\s*([\d.]+)", page)
    return {name.strip(): float(weight) for name, weight in found}


def kingsmarch_rewards(client: WikiClient) -> dict[str, dict]:
    """Every port's pool, keyed "port|name"."""
    weights = {**runegraft_weights(client.page("Runegraft")), **tattoo_weights(client.page("Tattoo"))}
    if not weights:
        raise WikiError("no drop weights found on the Runegraft and Tattoo pages; their tables have probably changed")
    rows = client.items(
        "(items.name LIKE 'Runegraft of%' OR items.name LIKE '%Tattoo of%') AND items.drop_enabled=1"
    )
    out = {}
    for r in rows:
        name, note = r["name"], ""
        weight = weights.get(name)
        if weight is None:
            guess = next((g for prefix, g in GUESSED_WEIGHTS.items() if name.startswith(prefix)), None)
            weight, note = guess or (0.0, NO_WEIGHT_NOTE)
        for tag in r["tags"].split(","):
            if port := PORT_TAGS.get(tag.strip()):
                out[f"{port}|{name}"] = {"weight": weight, "effect": plain_text(r["description"]), "note": note}
    return out


# ------------------------------------------------- numbers kept in the code


def _differences(page_name: str, page: str, numbers: list[tuple[str, float, str]]) -> list[str]:
    """Compare (label, the site's value, pattern that finds the wiki's value) with a page."""
    out = []
    for label, ours, pattern in numbers:
        m = re.search(pattern, page)
        if m is None:
            out.append(f"{label}: not found on the {page_name} page, which has been reworded. Check it by hand.")
        elif (theirs := float(m[1].replace(",", ""))) != ours:
            out.append(f"{label}: the {page_name} page says {theirs:g}, the site uses {ours:g}.")
    return out


def check_kingsmarch(client: WikiClient) -> list[str]:
    from .tools import kingsmarch as km

    numbers = [
        ("Smallest shipment", km.MIN_SHIPMENT, r"minimum of ([\d,]+) shipment value"),
        ("Largest shipment", km.MAX_SHIPMENT, r"maximum of ([\d,]+)\."),
        ("Most runegrafts in a shipment", km.RUNEGRAFT.cap, r"cap of (\d+) runegrafts per shipment"),
        ("Most tattoos in a shipment", km.TATTOO.cap, r"cap of (\d+) tattoos per shipment"),
        ("Value per runegraft (thousands)", km.RUNEGRAFT.value_per_drop / 1000, r"Runegrafts have a linear.*?every ~(\d+)k"),
        ("Value per tattoo (thousands)", km.TATTOO.value_per_drop / 1000, r"Tattoos have a linear.*?every ~(\d+)k"),
    ]
    numbers += [(f"{name} value", value, rf"\| {name} \|\| (\d+)") for name, value, _ in km.CROPS]
    for name, ore, bar in km.ORES:
        row = rf"\| {name} Ore<br>{name} Bar \|\| "
        numbers += [(f"{name} Ore value", ore, row + r"(\d+)<br>"), (f"{name} Bar value", bar, row + r"\d+<br>(\d+)")]
    return _differences("Kingsmarch", client.page("Kingsmarch"), numbers)


def check_gem_odds(client: WikiClient, rules: dict) -> list[str]:
    def percent(keys: list[str]) -> list[float]:
        total = sum(rules[k] for k in keys)
        return [round(100 * rules[k] / total, 2) for k in keys]

    level, quality, vaal, destroy = percent(["lens_level", "lens_quality", "lens_vaal", "lens_destroy"])
    out = _differences(
        "Doryani's Institute",
        client.page("Doryani's Institute"),
        [
            ("Lapidary Lens level chance", level, r"\(([\d.]+)%\) Change level"),
            ("Lapidary Lens quality chance", quality, r"\(([\d.]+)%\) Change quality"),
            ("Lapidary Lens Vaal chance", vaal, r"\(([\d.]+)%\) Change to Vaal"),
            ("Lapidary Lens destroy chance", destroy, r"\(([\d.]+)%\) Destroy"),
        ],
    )
    gems = client.page("Vaal Orb").partition("===Gems===")[2].partition("\n===Flasks")[0]
    if "1/4 chance on each possible effect" not in gems:
        out.append("Vaal Orb gem odds: not found on the Vaal Orb page, which has been reworded. Check them by hand.")
    elif set(percent(["nothing", "level", "quality", "vaal"])) != {25.0}:
        out.append("Vaal Orb gem odds: the Vaal Orb page says 25% for each result, the site uses something else.")
    return out
