"""Rebuild app/data/gem_xp.json: every gem's max level and the total experience to get there from level 1.

poe.ninja has neither, so they come from RePoE's export of the game files. Run it when a patch adds or changes gems:

    python -m app.update_gem_xp
"""
import json

import httpx

from .config import settings
from .tools.gems import GEM_XP_FILE

URL = "https://repoe-fork.github.io/gems.min.json"


def extract(export: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for key, gem in export.items():
        base = gem.get("base_item")
        if not base or key.endswith("Royale"):  # Royale has its own copies of some gems, with other levels
            continue
        name, top = gem["display_name"], base["max_level"]
        xp = gem["per_level"].get(str(top), {}).get("experience")  # already a running total
        if name not in out or top > out[name]["max_level"]:
            out[name] = {"max_level": top, "xp": xp or None}
    return dict(sorted(out.items()))


def main() -> None:
    r = httpx.get(URL, headers={"User-Agent": settings.ninja_user_agent}, timeout=120, follow_redirects=True)
    r.raise_for_status()
    gems = extract(r.json())
    if len(gems) < 500:
        raise SystemExit(f"Only {len(gems)} gems found, so the export has probably changed. Nothing written.")
    lines = ",\n".join(f"  {json.dumps(name, ensure_ascii=False)}: {json.dumps(gem)}" for name, gem in gems.items())
    GEM_XP_FILE.parent.mkdir(exist_ok=True)
    GEM_XP_FILE.write_text("{\n" + lines + "\n}\n", encoding="utf-8")
    print(f"Wrote {len(gems)} gems to {GEM_XP_FILE}")


if __name__ == "__main__":
    main()
