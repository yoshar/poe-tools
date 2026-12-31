(function () {
  const $ = (id) => document.getElementById(id);
  if (!$("costs")) return;
  const esc = Items.esc;
  const { price, pct, signed, ago } = GemTable;
  let market = null; // the server's answer, at poe.ninja's costs
  let current = null; // the calculator's last answer
  const query = new URLSearchParams(location.search);

  const rate = () => Number($("divine-rate").dataset.rate) || (market && market.chaos_per_divine);
  const div = (v) => (v == null || !rate() ? "" : `${(v / rate()).toFixed(2)} div`);

  // "Vaal Arc 20/20", "Level 21, any quality" or "23% quality, any level": what a buyer cares about.
  function targetText(o, gemName) {
    const vaal = o.name === gemName ? "" : o.name + " ";
    if (o.level === "Any") return `${vaal}${o.quality} quality, any level`;
    if (o.quality === "Any") return `${vaal}${vaal ? "level" : "Level"} ${o.level}, any quality`;
    return `${vaal}${o.level}/${o.quality.replace("%", "")}`;
  }
  const target = (o, gemName) =>
    `<div class="target"><b>${esc(targetText(o, gemName))}</b> <span class="muted small">${price(o.chaos)} · ${pct(o.chance)}</span></div>`;
  const targets = (g, n = 3) =>
    g.targets.length ? g.targets.slice(0, n).map((o) => target(o, g.name)).join("") : `<span class="muted">Nothing profits</span>`;

  const doublePays = (g) => g.smart.profit > g.single.profit + 0.005;
  function doubleCells(g) {
    if (!doublePays(g)) {
      const why = `title="Selling after the Vaal Orb is always better"`;
      return `<td class="num group-start muted" ${why}>–</td><td class="num muted" ${why}>–</td>`;
    }
    const warnings = g.lens_unreliable ? [`${pct(g.lens_weak_share)} of this rests on unreliable prices`] : [];
    return `<td class="num group-start">${signed(g.smart.profit)}${Items.warnBadge(warnings)}</td><td class="num">${pct(g.smart.roi)}</td>`;
  }

  const marketTable = GemTable.create("market", {
    sortKey: "single",
    columns: 10,
    searchEl: $("search"),
    text: (g) => `${g.name} ${g.kind} ${g.targets.map((o) => targetText(o, g.name)).join(" ")}`,
    visible: (g) => (g.gamble ? $("show-gambles").checked : $("show-weak").checked || !g.unreliable),
    values: (g) => ({
      name: g.name.toLowerCase(), target: g.targets.length ? targetText(g.targets[0], g.name) : null, cost: g.input_cost, single: g.single.profit,
      smart: !doublePays(g) || (g.lens_unreliable && !$("show-weak").checked) ? null : g.smart.profit, // unreliable ones sort last
      smartRoi: !doublePays(g) || (g.lens_unreliable && !$("show-weak").checked) ? null : g.smart.roi,
      roi: g.single.roi, chance: g.single.chance_of_profit, tries: g.single.tries_to_average_out,
    }),
    row: (g) => {
      const warnings = g.warnings.slice();
      if (g.weak_share > 0.25) warnings.push(`${pct(g.weak_share)} of its value rests on unreliable prices`);
      return `<tr class="${g.unreliable ? "weak-row" : ""}">
        <td>${Items.link(g.item, { warnings })}${g.gamble ? ` <span class="tag">gamble</span>` : ""}</td>
        <td title="${esc(g.input_label)}">${startText(g)}<div class="muted small">${price(g.input_cost)}c</div></td>
        <td>${targets(g)}</td>
        <td class="num group-start"><b>${signed(g.single.profit)}</b></td>
        <td class="num">${pct(g.single.roi)}</td>
        <td class="num">${pct(g.single.chance_of_profit)}</td>
        <td class="num">${g.single.tries_to_average_out == null ? "–" : price(g.single.tries_to_average_out, 0)}</td>
        ${doubleCells(g)}
        <td><button type="button" class="link" data-gem="${esc(g.name)}">Details</button></td></tr>`;
    },
  });

  // Function declaration, so the table above can use it.
  function startText(g) {
    return g.kind === "XP quality" ? `Level ${g.start_level}` : `${g.start_level}/20`;
  }

  // --- calculator ---
  function strategyRow(name, s, note) {
    return `<tr><td><b>${name}</b><div class="small muted">${note}</div></td>
      <td class="num">${price(s.cost)}</td><td class="num">${price(s.revenue)}</td>
      <td class="num"><b>${signed(s.profit)}</b> <span class="small muted">${div(s.profit)}</span></td>
      <td class="num">${pct(s.roi)}</td><td class="num">${pct(s.chance_of_profit)}</td>
      <td class="num">${s.tries_to_average_out == null ? "–" : price(s.tries_to_average_out, 0)}</td></tr>`;
  }

  function outcomeTable(outcomes, lens) {
    return `<div class="table-wrap"><table><thead><tr><th>Result</th><th class="num">Level</th><th class="num">Quality</th><th class="num">Chance</th><th class="num">Sells for</th>
      <th class="num">Profit</th>${lens ? "<th>Then</th>" : ""}</tr></thead><tbody>${outcomes
        .map(
          (o) => `<tr class="${o.warnings.length ? "weak-row" : ""}"><td>${esc(o.name)}${Items.warnBadge(o.warnings)}</td><td class="num">${esc(o.level)}</td><td class="num">${esc(o.quality)}</td>
        <td class="num">${pct(o.chance)}</td><td class="num">${price(o.chaos)}</td><td class="num">${signed(o.profit)}</td>${
          lens ? `<td>${o.lens_gain > 0 ? `Double corrupt (${signed(o.lens_gain)})` : "Sell"}</td>` : ""
        }</tr>`
        )
        .join("")}</tbody></table></div>`;
  }

  function renderCalc() {
    if (!current) return;
    const g = current.gem;
    const levels = g ? g.start_levels : [];
    const picked = $("start").value;
    $("start").innerHTML =
      `<option value="">Best level${g && !picked ? ` (${g.start_level})` : ""}</option>` +
      levels.map((lv) => `<option value="${lv}">Level ${lv}</option>`).join("");
    $("start").value = levels.includes(Number(picked)) ? picked : "";
    if (!g) {
      $("calc").innerHTML = `<p class="warn">⚠ poe.ninja has no price for this gem at that level. Type your gem cost above.</p>`;
      return;
    }
    const good = g.single.profit > 0;
    const warns = g.warnings.map((w) => `Gem cost: ${w}.`);
    if (g.gamble) warns.push("Too rare to corrupt at scale, so treat this as a gamble rather than an average.");
    if (g.weak_share > 0.25) warns.push(`${pct(g.weak_share)} of the value rests on unreliable prices.`);
    if (g.lens_unreliable && !g.unreliable) warns.push(`When double corrupting, ${pct(g.lens_weak_share)} of the value rests on unreliable prices.`);
    if (!current.lens_used) warns.push("poe.ninja has no Doryani's Institute price, so double corrupting counts as free.");
    if (!current.vaal_orb_used) warns.push("poe.ninja has no Vaal Orb price, so it counts as free.");
    $("calc").innerHTML = `
      <div class="calc-head">${Items.link(g.item)}<span class="muted small">${esc(g.input_label)} for ${price(g.input_cost)}c</span></div>
      <div class="verdict ${good ? "good" : "bad"}">${good ? "Makes" : "Loses"} ${price(Math.abs(g.single.profit))}c on average with a Vaal Orb</div>
      <div class="looking"><span class="muted small">Looking for</span>${targets(g, 5)}</div>
      ${warns.map((w) => `<p class="warn">⚠ ${esc(w)}</p>`).join("")}
      <div class="table-wrap"><table><thead><tr><th>Plan</th><th class="num">Cost</th><th class="num">Average value</th>
        <th class="num">Average profit</th><th class="num">ROI</th><th class="num">Chance of profit</th><th class="num">Tries to average out</th></tr></thead><tbody>
        ${strategyRow("Vaal Orb, then sell", g.single, "Corrupt once")}
        ${strategyRow("Always double corrupt", g.double, "Vaal Orb, then the lens on every gem")}
        ${strategyRow("Double corrupt when it pays", g.smart, "Vaal Orb, then the lens only where it beats selling")}
      </tbody></table></div>
      <div class="split">
        <div><h3>After a Vaal Orb</h3>${outcomeTable(g.outcomes, true)}</div>
        <div><h3>After double corrupting</h3>${outcomeTable(g.double_outcomes, false)}</div>
      </div>`;
  }

  // --- loading ---
  function costParams() {
    const p = new URLSearchParams();
    for (const id of ["vaal_cost", "lens_cost"]) if ($(id).value.trim() !== "") p.set(id, $(id).value.trim());
    return p;
  }

  // The visitor's cost, or poe.ninja's while the box is empty or half typed.
  function cost(id, ninja) {
    const v = $(id).value.trim() === "" ? NaN : Number($(id).value);
    return v >= 0 ? v : ninja || 0;
  }
  const showMarket = () =>
    market && marketTable.set(market.gems.map((g) => GemCosts.apply(g, cost("vaal_cost", market.vaal_orb_ninja), cost("lens_cost", market.lens_ninja))));

  let marketSeq = 0;
  async function loadMarket() {
    const mine = ++marketSeq;
    const r = await fetch("/api/tools/gem-corruption");
    if (mine !== marketSeq) return;
    if (!r.ok) return void ($("summary").textContent = "Couldn't load prices.");
    market = await r.json();
    if (mine !== marketSeq) return;
    $("summary").textContent = `${market.league} · all prices in chaos · updated ${ago(market.prices_updated_at)}`;
    if (market.vaal_orb_ninja != null) $("vaal_cost").placeholder = price(market.vaal_orb_ninja, 2) + " (poe.ninja)";
    if (market.lens_ninja != null) $("lens_cost").placeholder = price(market.lens_ninja, 1) + " (poe.ninja)";
    picker.set(market.gems.map((g) => ({ name: g.name, icon: g.item.icon })));
    showMarket();
    if (!$("gem").value) {
      const top = market.gems.find((g) => !g.unreliable && !g.gamble) || market.gems[0];
      if (top) $("gem").value = top.name;
    }
  }

  let gemSeq = 0;
  async function loadGem() {
    const name = $("gem").value.trim();
    if (!name) return;
    const p = costParams();
    p.set("name", name);
    if ($("gem_cost").value.trim() !== "") p.set("gem_cost", $("gem_cost").value.trim());
    if ($("start").value) p.set("start", $("start").value);
    const mine = ++gemSeq;
    const r = await fetch("/api/tools/gem-corruption/gem?" + p);
    if (!r.ok || mine !== gemSeq) return; // still typing a name, or a newer request is on its way
    current = await r.json();
    if (mine !== gemSeq) return;
    const url = costParams();
    url.set("gem", name);
    history.replaceState(null, "", "/tools/gem-corruption?" + url);
    renderCalc();
  }

  const later = (fn) => {
    let t;
    return () => (clearTimeout(t), (t = setTimeout(fn, 250)));
  };
  const reload = () => loadMarket().then(loadGem);
  const soonAll = later(() => (showMarket(), loadGem())), soonGem = later(loadGem);

  for (const id of ["vaal_cost", "lens_cost"]) {
    if (query.get(id)) $(id).value = query.get(id);
    $(id).addEventListener("input", soonAll);
  }
  if (query.get("gem")) $("gem").value = query.get("gem");
  $("costs").addEventListener("submit", (e) => e.preventDefault());
  $("start").addEventListener("change", loadGem);
  const newGem = () => {
    $("start").value = "";
    $("gem_cost").value = ""; // the old gem's price doesn't fit the new one
  };
  const picker = Picker.create($("gem"), { onPick: () => (newGem(), loadGem()) });
  $("gem").addEventListener("input", () => (newGem(), soonGem()));
  $("gem_cost").addEventListener("input", soonGem);
  for (const id of ["show-weak", "show-gambles"]) $(id).addEventListener("change", marketTable.render);
  $("market").addEventListener("click", (e) => {
    const b = e.target.closest("[data-gem]");
    if (!b) return;
    $("gem").value = b.dataset.gem;
    newGem();
    loadGem();
    $("calculator").scrollIntoView({ behavior: "smooth" });
  });
  document.addEventListener("divine-rate", renderCalc);

  reload();
  Items.keepFresh(reload);
})();
