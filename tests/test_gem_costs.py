"""The browser's sums for a visitor's own costs (static/gem_costs.js) give what the server would."""
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from app.models import ItemPrice
from app.tools.gems import DEFAULT_RULES, Costs, evaluate, group_gems, possible_vaal_names, vaal_name

SCRIPT = Path(__file__).parent.parent / "app" / "static" / "gem_costs.js"
NAMES = ["Arc", "Vaal Arc", "Arc of Surging", "Vaal Arc (Arc of Surging)", "Grace", "Vaal Grace", "Empower Support",
         "Faster Casting Support", "Awakened Enlighten Support"]


def _market(seed=3):
    rnd, rows = random.Random(seed), []
    for name in NAMES:
        top = 3 if "Empower" in name else 4 if "Enlighten" in name else 20
        lines = [(top, 20, False), (top, None, False), (1, 20, False), (top, 20, True), (top + 1, 20, True), (top, 23, True), (1, 23, True), (top + 1, None, True)]
        for level, quality, corrupted in lines:
            rows.append(ItemPrice(
                name=name, item_key=f"{name}{level}{quality}{corrupted}", gem_level=level, gem_quality=quality,
                corrupted=corrupted, chaos_value=round(rnd.uniform(1, 300), 1), listing_count=rnd.choice([2, 50, 200]),
            ))
    return group_gems(rows, DEFAULT_RULES)


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")
@pytest.mark.parametrize("vaal,lens", [(0, 0), (1.5, 40), (30, 5), (500, 1000)])
def test_browser_sums_match_the_server(vaal, lens):
    gems = _market()
    at_ninja = [evaluate(g, Costs(1.0, 60.0, 2.0), DEFAULT_RULES) for g in gems.values()]
    mine = [evaluate(g, Costs(vaal, lens, 2.0), DEFAULT_RULES) for g in gems.values()]
    sent = json.dumps([{"name": e.name, "input_cost": e.input_cost, "warnings": e.warnings, "paths": e.paths, "results": e.results} for e in at_ninja])
    code = SCRIPT.read_text() + f"\nconsole.log(JSON.stringify({sent}.map((g) => GemCosts.apply(g, {vaal}, {lens}))))"
    got = json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)
    assert len(got) == len(mine) > 5
    for js, py, before in zip(got, mine, at_ninja):
        assert py.start_level == before.start_level  # costs never change which level is best
        for key in ("cost", "revenue", "profit", "roi", "chance_of_profit"):
            assert js["single"][key] == pytest.approx(getattr(py.single, key), abs=1e-3), (py.name, key)
        tries = py.single.tries_to_average_out
        assert js["single"]["tries_to_average_out"] == (None if tries is None else pytest.approx(tries, rel=1e-2, abs=1))
        for key in ("cost", "revenue", "profit", "roi"):
            assert js["smart"][key] == pytest.approx(getattr(py.smart, key), abs=1e-3), (py.name, key)
        assert js["lens_weak_share"] == pytest.approx(py.lens_weak_share, abs=1e-4)
        assert js["lens_unreliable"] == py.lens_unreliable
        assert [(o["name"], o["level"], o["quality"]) for o in js["targets"]] == [(o.name, o.level, o.quality) for o in py.targets]


def test_one_gems_query_names_every_vaal_version():
    known = set(NAMES) | {"Vaal Impurity of Fire", "Purity of Fire", "Arc of the X of Y"}
    for name in known:
        found = vaal_name(name, known)
        assert found is None or found in possible_vaal_names(name)
