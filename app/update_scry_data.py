"""Rebuild app/data/scry_maps.json, the poedb snapshot a new database starts from.

    python -m app.update_scry_data

The running site reads poedb itself every week, so this only needs a rerun now and then, to keep fresh installs from
looking up every new map's page.
"""
import json

from .scry_sources import SNAPSHOT_FILE, PoedbClient, load_snapshot


def main() -> None:
    known = {m["name"]: m["kind"] for m in load_snapshot()["maps"]} if SNAPSHOT_FILE.exists() else {}
    client = PoedbClient(pause=0.2)
    try:
        page = client.cards_page()
        maps = []
        for name, area in page["areas"].items():
            kind = known.get(name) or client.map_kind(area["page"])
            maps.append({"name": name, "kind": kind, "cards": sorted(area["cards"])})
    finally:
        client.close()
    maps.sort(key=lambda m: m["name"])
    lines = ",\n".join("  " + json.dumps(m, ensure_ascii=False) for m in maps)
    cards = ",\n".join(f"  {json.dumps(n, ensure_ascii=False)}: {json.dumps(c, ensure_ascii=False)}" for n, c in sorted(page["cards"].items()))
    SNAPSHOT_FILE.write_text(f'{{"maps": [\n{lines}\n],\n"cards": {{\n{cards}\n}}}}\n', encoding="utf-8")
    print(f"{len(maps)} maps, {len(page['cards'])} cards")


if __name__ == "__main__":
    main()
