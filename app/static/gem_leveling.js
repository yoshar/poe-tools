(function () {
  const $ = (id) => document.getElementById(id);
  if (!$("leveling")) return;
  const { price, signed, ago } = GemTable;

  const xp = (v) => (v == null ? "–" : v >= 1e9 ? (v / 1e9).toFixed(2) + "B" : Math.round(v / 1e6) + "M");
  const RARE = "Expensive at level 1 and few are for sale";
  const tags = (g) =>
    (g.rare ? `<span class="tag" title="${RARE}">Rare</span>` : "") +
    (g.weak ? `<span class="tag weak" title="${g.warnings.join("\n")}">Weak</span>` : "");

  const table = GemTable.create("leveling", {
    sortKey: "profit_per_100m",
    columns: 9,
    searchEl: $("search"),
    text: (g) => g.name,
    visible: (g) => (!$("hide-weak").checked || !g.weak) && (!$("vendor").checked || g.vendor),
    values: (g) => ({ ...g, name: g.name.toLowerCase() }),
    row: (g) => `<tr class="${g.weak ? "weak-row" : ""}">
        <td>${Items.link(g.item)}</td><td class="nowrap">${tags(g)}</td>
        <td class="num">${g.max_level}</td><td class="num">${price(g.buy)}</td><td class="num">${price(g.sell)}</td>
        <td class="num">${signed(g.profit)}</td>
        <td class="num"${g.with_quality ? ' title="With 20% quality, which halves it"' : ""}>${xp(g.xp)}${g.with_quality ? "*" : ""}</td>
        <td class="num"><b>${signed(g.profit_per_100m)}</b></td>
        <td class="num">${g.sell_listings == null ? "–" : g.sell_listings}</td></tr>`,
  });

  async function load() {
    const r = await fetch("/api/tools/gem-leveling");
    if (!r.ok) return void ($("summary").textContent = "Couldn't load prices.");
    const data = await r.json();
    $("summary").textContent = `${data.league} · all prices in chaos · updated ${ago(data.prices_updated_at)}`;
    table.set(data.gems);
  }

  for (const id of ["hide-weak", "vendor"]) $(id).addEventListener("change", table.render);
  load();
  setInterval(load, 5 * 60 * 1000); // pick up new prices while the page is open
})();
