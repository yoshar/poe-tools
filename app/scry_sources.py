"""Where the scry tool's data comes from, read once a week.

* poedb's Divination Cards page: which cards drop in which map, plus each card's stack size and reward.
* wraeclast.cards (https://github.com/navali-creations/wraeclast-cards): how often each card came out of stacked
  decks, per league. Its files are public but undocumented, so everything read from them is checked first.
"""
import json
import logging
import re
import time
from datetime import timedelta
from html.parser import HTMLParser
from pathlib import Path

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .ingest import current_league
from .models import DivCard, DropLeague, FetchLog, Patch, ScryMap, utcnow
from .patches import current_patch
from .refreshes import CHECK

log = logging.getLogger(__name__)

POEDB_URL = "https://poedb.tw/us/"
CARDS_PAGE = "Divination_Cards"
WRAECLAST_URL = "https://wraeclast.cards"
SNAPSHOT_FILE = Path(__file__).parent / "data" / "scry_maps.json"

SYNC_EVERY = timedelta(days=7)  # also in REFRESHES in refreshes.py
RETRY_AFTER = timedelta(hours=6)  # after a failed read
MIN_AREAS = 60  # poedb lists about 135; far fewer means the page changed or came back incomplete
MAX_LOOKUPS = 40  # map pages read in one sync, to find out what kind of map a new name is

# Only ordinary Atlas maps can be scried ("non-Unique Maps with bonus objectives").
KINDS = ["map", "unique", "other", "unknown"]


# ----------------------------------------------------------------------- poedb


class _Node:
    def __init__(self, tag: str, attrs: dict, parent=None):
        self.tag, self.attrs, self.parent, self.children = tag, attrs, parent, []

    def walk(self):
        """Every node and piece of text below this one, in page order. Not recursive: broken pages nest very deep."""
        todo = [self]
        while todo:
            n = todo.pop()
            yield n
            if isinstance(n, _Node):
                todo.extend(reversed(n.children))

    def find(self, tag: str | None = None, cls: str | None = None) -> list["_Node"]:
        return [
            n for n in self.walk()
            if isinstance(n, _Node) and n is not self and (tag is None or n.tag == tag) and (cls is None or cls in (n.attrs.get("class") or "").split())
        ]

    def text(self) -> str:
        return "".join(n if isinstance(n, str) else "\n" if n.tag == "br" else "" for n in self.walk())


class _Tree(HTMLParser):
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}

    def __init__(self, html: str):
        super().__init__(convert_charrefs=True)
        self.root = self.cur = _Node("root", {})
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        node = _Node(tag, dict(attrs), self.cur)
        self.cur.children.append(node)
        if tag not in self.VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(_Node(tag, dict(attrs), self.cur))

    def handle_endtag(self, tag):
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:  # ignore end tags that were never opened
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.children.append(data)

    def by_id(self, id_: str) -> _Node:
        for n in self.root.walk():
            if isinstance(n, _Node) and n.attrs.get("id") == id_:
                return n
        raise ValueError(f"poedb's page has no {id_!r} section any more")


def _clean(s: str) -> str:
    return re.sub(r"[ \t\xa0]+", " ", s).strip()


def parse_cards_page(html: str) -> dict:
    """{"areas": {map: {"page", "cards"}}, "cards": {name: {"stack_size", "reward", "disabled"}}}"""
    tree = _Tree(html)
    areas = {}
    for tr in tree.by_id("Areas").find("tr"):
        links = tr.find("a")
        area = [a for a in links if "WorldAreas" in (a.attrs.get("class") or "").split()]
        names = [_clean(a.text()) for a in links if "DivinationCard" in (a.attrs.get("class") or "").split()]
        if area and names:
            areas[_clean(area[0].text())] = {"page": area[0].attrs.get("href", ""), "cards": list(dict.fromkeys(names))}
    if len(areas) < MIN_AREAS:
        raise ValueError(f"poedb lists only {len(areas)} areas with cards; expected at least {MIN_AREAS}")

    cards = {}
    for section, disabled in (("DivinationCardsItem", False), ("DisabledItem", True)):
        for box in tree.by_id(section).find("div", "col"):
            named = [a for a in box.find("a", "DivinationCard") if _clean(a.text())]
            if not named:
                continue
            # Read line by line: across the whole box "1 / 7" runs into a reward like "3x Chaos Orb".
            stacks = [re.search(r"Stack Size:\s*\d+\s*/\s*(\d+)", p.text()) for p in box.find("div", "property")]
            stack = next((m for m in stacks if m), None)
            reward = [_clean(line) for mod in box.find("div", "explicitMod") for line in mod.text().split("\n")]
            cards[_clean(named[0].text())] = {
                "stack_size": int(stack[1]) if stack else 1,
                "reward": "\n".join(r for r in reward if r),
                "disabled": disabled,
            }
    return {"areas": areas, "cards": cards}


def parse_map_kind(html: str) -> str:
    """What kind of map a poedb map page describes, from the map's Atlas popup.

    Ordinary maps have a bonus objective ("Bonus: Kill boss of rare version of this map"); uniques have one that
    counts toward unique maps; guardian, nightmare, Vaal Temple and Zana memory maps have none.
    """
    for n in _Tree(html).root.find("div", "NormalItemPopup"):
        text = _clean(n.text().replace("\n", " "))
        if "Bonus:" in text:
            return "unique" if "from Unique Maps" in text else "map"
    return "other"


class PoedbClient:
    def __init__(self, transport: httpx.BaseTransport | None = None, pause: float = 1.0):
        self._http = httpx.Client(
            base_url=POEDB_URL, headers={"User-Agent": settings.source_user_agent}, timeout=60,
            follow_redirects=True, transport=transport,
        )
        self._pause = pause

    def close(self) -> None:
        self._http.close()

    def cards_page(self) -> dict:
        r = self._http.get(CARDS_PAGE)
        r.raise_for_status()
        return parse_cards_page(r.text)

    def map_kind(self, page: str) -> str:
        time.sleep(self._pause)
        r = self._http.get(page)
        r.raise_for_status()
        return parse_map_kind(r.text)


def load_snapshot() -> dict:
    """The poedb data committed with the code, so a new database works at once: {"maps": [...], "cards": {...}}"""
    return json.loads(SNAPSHOT_FILE.read_text(encoding="utf-8"))


def _entry(kind: str, cards: list[str]) -> dict:
    return {"kind": kind, "scryable": kind == "map", "cards": sorted(cards)}


def find_kinds(areas: dict, known: dict[str, str], client: PoedbClient) -> dict[str, str]:
    """Kind of every area. Only maps not known yet cost a request."""
    kinds, looked = {}, 0
    for name, area in areas.items():
        kind = known.get(name, "unknown")
        if kind == "unknown" and looked < MAX_LOOKUPS:
            looked += 1
            try:
                kind = client.map_kind(area["page"])
            except httpx.HTTPError as exc:
                log.warning("couldn't read poedb's page for %s: %s", name, exc)
        kinds[name] = kind
    return kinds


def apply_maps(patch: Patch, entries: dict[str, dict]) -> dict[str, int]:
    """Bring the patch's maps in line with poedb, leaving hand edits alone where poedb hasn't changed."""
    n = {"added": 0, "changed": 0, "removed": 0}
    rows = {m.name: m for m in patch.scry_maps}
    for name, e in entries.items():
        row = rows.get(name)
        if row is None:
            patch.scry_maps.append(
                ScryMap(name=name, kind=e["kind"], scryable=e["scryable"], cards=list(e["cards"]), source=e, removed=False)
            )
            n["added"] += 1
        elif row.source != e:
            row.kind, row.scryable, row.cards, row.source, row.removed = e["kind"], e["scryable"], list(e["cards"]), e, False
            n["changed"] += 1
    for name, row in rows.items():
        if name not in entries and row.source is not None:
            patch.scry_maps.remove(row)
            n["removed"] += 1
    return n


def _store_cards(session: Session, cards: dict[str, dict]) -> None:
    for name, c in cards.items():
        session.merge(DivCard(name=name, **c))


def seed_scry(session: Session) -> None:
    """Fill the current patch from the committed snapshot when it has no maps at all."""
    patch = current_patch(session)
    if patch is None or patch.scry_maps:
        return
    snap = load_snapshot()
    apply_maps(patch, {m["name"]: _entry(m["kind"], m["cards"]) for m in snap["maps"]})
    _store_cards(session, snap["cards"])
    session.commit()


def sync_poedb(session: Session, client: PoedbClient) -> str:
    page = client.cards_page()
    patch = current_patch(session)
    if patch is None:
        return "No current patch"
    known = {m["name"]: m["kind"] for m in load_snapshot()["maps"]}
    known |= {m.name: m.source["kind"] for m in patch.scry_maps if m.source}
    kinds = find_kinds(page["areas"], known, client)
    n = apply_maps(patch, {name: _entry(kinds[name], a["cards"]) for name, a in page["areas"].items()})
    _store_cards(session, page["cards"])
    unknown = sorted(m.name for m in patch.scry_maps if m.kind == "unknown" and not m.scryable and not m.removed)
    summary = f"{len(page['areas'])} maps: {n['added']} added, {n['changed']} changed, {n['removed']} removed"
    return "\n".join([summary] + [f"{CHECK}Can {name} be scried? Tick it in Admin, or remove it" for name in unknown])


# --------------------------------------------------------------- wraeclast.cards


class WraeclastClient:
    def __init__(self, transport: httpx.BaseTransport | None = None):
        self._http = httpx.Client(
            base_url=WRAECLAST_URL, headers={"User-Agent": settings.source_user_agent, "Accept": "application/json"},
            timeout=60, follow_redirects=True, transport=transport,
        )

    def close(self) -> None:
        self._http.close()

    def _get(self, path: str) -> dict:
        r = self._http.get(path)
        r.raise_for_status()
        return r.json()

    def leagues(self) -> list[dict]:
        return self._get("/data/drop-rates/index.json")["games"]["poe1"]["leagues"]

    def counts(self, url: str) -> dict[str, int]:
        counts = {c["name"]: int(c["count"] or 0) for c in self._get(url)["cards"]}
        if not sum(counts.values()):
            raise ValueError(f"wraeclast.cards has no counts in {url}")
        if not counts.get("Rain of Chaos"):  # the most common card, which weights are scaled by
            raise ValueError(f"wraeclast.cards has no Rain of Chaos in {url}")
        return counts


def sync_wraeclast(session: Session, client: WraeclastClient) -> str:
    """Fetch every league that changed since last time (normally just the running one)."""
    listed = client.leagues()
    if not listed:
        raise ValueError("wraeclast.cards lists no PoE1 leagues")
    fetched = []
    for lg in listed:
        row = session.get(DropLeague, lg["id"])
        if row is None or row.generated_at != lg["generated_at"]:
            counts = client.counts(lg["url"])
            row = row or DropLeague(id=lg["id"])
            row.counts, row.observed_total, row.generated_at = counts, sum(counts.values()), lg["generated_at"]
            session.add(row)
            fetched.append(lg["name"])
        row.name, row.historical = lg["name"], bool(lg["historical"])
    return f"{len(listed)} leagues, updated: {', '.join(fetched) or 'none'}"


# ------------------------------------------------------------------------- running


def last_run(session: Session, source: str, only_ok: bool = False) -> FetchLog | None:
    runs = select(FetchLog).where(FetchLog.source == source).order_by(FetchLog.started_at.desc()).limit(1)
    return session.scalar(runs.where(FetchLog.ok) if only_ok else runs)


def is_due(session: Session, source: str) -> bool:
    """After a week, or when a new league has started. A failed read is tried again after a while."""
    last, good = last_run(session, source), last_run(session, source, only_ok=True)
    if last is None:
        return True
    if not last.ok:
        return utcnow() - last.started_at >= RETRY_AFTER
    league = current_league(session)
    return utcnow() - good.started_at >= SYNC_EVERY or (league is not None and league.first_seen_at > good.started_at)


def run_sync(session: Session, name: str, sync, client) -> FetchLog:
    """Run one source's sync. On failure the old data stays and the reason shows on /refreshes."""
    started, ok = utcnow(), True
    try:
        message = sync(session, client)
        session.commit()
    except Exception as exc:
        session.rollback()
        ok, message = False, f"Failed: {exc}"
        log.exception("%s sync failed", name)
    entry = FetchLog(source=name, started_at=started, finished_at=utcnow(), ok=ok, message=message)
    session.add(entry)
    session.commit()
    return entry


SOURCES = [("poedb", sync_poedb, PoedbClient), ("wraeclast.cards", sync_wraeclast, WraeclastClient)]


def sync_sources(session: Session, force: bool = False, only: str | None = None) -> None:
    for name, sync, make_client in SOURCES:
        if only is not None and name != only:
            continue
        if not force and not is_due(session, name):
            continue
        client = make_client()
        try:
            row = run_sync(session, name, sync, client)
            log.info("%s: %s", name, row.message)
        finally:
            client.close()
