(function () {
  const $ = (id) => document.getElementById(id);
  if (!$("leveling")) return;
  const { price, pct, signed, ago } = GemTable;

  const table = GemTable.create("leveling", {
    sortKey: "profit",
    columns: 7,
    searchEl: $("search"),
    text: (g) => g.name,
    visible: (g) => $("show-weak").checked || !g.unreliable,
    values: (g) => ({ ...g, name: g.name.toLowerCase() }),
    row: (g) => `<tr class="${g.unreliable ? "weak-row" : ""}">
        <td>${Items.link(g.item, { warnings: g.warnings })}</td>
        <td class="num">${g.max_level}</td><td class="num">${price(g.buy)}</td><td class="num">${price(g.sell)}</td>
        <td class="num"><b>${signed(g.profit)}</b></td><td class="num">${pct(g.roi)}</td>
        <td class="num">${g.sell_listings == null ? "–" : g.sell_listings}</td></tr>`,
  });

  async function load() {
    const r = await fetch("/api/tools/gem-leveling");
    if (!r.ok) return void ($("summary").textContent = "Couldn't load prices.");
    const data = await r.json();
    $("summary").textContent = `${data.league} · all prices in chaos · updated ${ago(data.prices_updated_at)}`;
    table.set(data.gems);
  }

  $("show-weak").addEventListener("change", table.render);
  load();
  setInterval(load, 5 * 60 * 1000); // pick up new prices while the page is open
})();
