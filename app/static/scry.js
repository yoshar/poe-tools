(function () {
  const $ = (id) => document.getElementById(id);
  if (!$("maps")) return;
  const { price, pct, ago } = GemTable;
  const esc = Items.esc;

  const WHY = { cheap: "", no_data: "no weight data", disabled: "doesn't drop", unpriced: "no trades", weak: "weak price" };
  const wiki = (name) => "https://www.poewiki.net/wiki/" + encodeURIComponent((name + " Map").replace(/ /g, "_"));
  const weight = (w) => (w == null ? "–" : w < 10 ? w.toFixed(1) : price(w, 0));
  const score = (s) => (s > 0 && s < 1 ? "<1" : s.toFixed(0));

  const counted = (c) => `<div class="scry-card">
      <span>${Items.link(c.item, { warnings: c.warnings })}${c.changed ? ' <span class="tag" title="Its drop weight changed this league">New weight</span>' : ""}${c.derived ? ` <span class="tag" title="${esc(c.derived)}${c.market_price == null ? "" : `. The card itself trades at ${price(c.market_price)}c`}">From reward</span>` : ""}${c.assumed ? ' <span class="tag" title="There is no drop data for this card. The weight is the community consensus.">Assumed weight</span>' : ""}</span>
      <span class="num">${price(c.price)}</span><span class="num">${weight(c.weight)}</span><span class="num">${pct(c.share)}</span></div>`;
  function others(cards) {
    if (!cards.length) return "";
    const one = (c) => {
      const why = [c.price == null ? "" : price(c.price) + "c", WHY[c.status]].filter(Boolean).join(", ");
      return `<a class="scry-other" href="${esc(c.item.wiki_url)}" target="_blank" rel="noopener" data-item="${esc(
        JSON.stringify({ name: c.name, base_type: c.item.base_type, details: c.item.details })
      )}">${esc(c.name)}</a>${why ? ` (${why})` : ""}`;
    };
    return `<div class="small muted scry-rest">Not counted: ${cards.map(one).join(", ")}</div>`;
  }
  const isCounted = (c) => c.status === "counted";

  const table = GemTable.create("maps", {
    sortKey: "score",
    columns: 3,
    empty: "No maps match.",
    searchEl: $("search"),
    text: (m) => [m.name, ...m.cards.map((c) => c.name)].join(" "),
    visible: () => true,
    values: (m) => ({ name: m.name.toLowerCase(), score: m.raw_score }),
    row: (m) => `<tr class="${m.weak ? "weak-row" : ""}">
        <td><a class="scry-map" href="${wiki(m.name)}" target="_blank" rel="noopener">${esc(m.name)}</a></td>
        <td class="num"><b>${score(m.score)}</b><div class="scry-bar"><i style="width:${m.score.toFixed(1)}%"></i></div></td>
        <td>${m.cards.filter(isCounted).map(counted).join("")}${others(m.cards.filter((c) => !isCounted(c)))}</td></tr>`,
  });

  function showBest(maps) {
    const [best, next] = maps;
    $("best").hidden = !best || !best.raw_score;
    if ($("best").hidden) return;
    const top = best.cards[0];
    $("best").innerHTML = `<div class="callout-main"><span class="callout-label">Scry this map</span>
        <span class="callout-value">${esc(best.name)}</span></div>
      <div class="callout-main"><span class="callout-label">${esc(top.name)} is ${pct(top.share)} of its value</span>
        ${next ? `<span class="callout-label">Next best: ${esc(next.name)}, worth ${score(next.score)}% as much</span>` : ""}
        ${best.weak ? `<span class="callout-warn">⚠ A good part of this rests on uncertain data. Hover the ⚠ below.</span>` : ""}</div>`;
  }

  let latest = 0;
  async function load() {
    const turn = ++latest;
    const q = new URLSearchParams({ min_price: $("min-price").value, skip_weak: $("skip-weak").checked });
    const r = await fetch("/api/tools/scry?" + q);
    if (turn !== latest) return; // a newer request is on its way
    if (!r.ok) return void ($("summary").textContent = "Couldn't load prices.");
    const data = await r.json(), w = data.weights;
    $("summary").textContent = w.ready
      ? `${data.league} · prices updated ${ago(data.prices_updated_at)}`
      : "Waiting for the first drop data from wraeclast.cards. Reload in a minute.";
    if (w.ready) $("weights-from").textContent = `${price(w.cards_seen / 1e6)} million cards from stacked decks, ${w.leagues.join(", ")}`;
    showBest(data.maps);
    table.set(data.maps);
  }

  let timer;
  $("min-price").addEventListener("input", () => (clearTimeout(timer), (timer = setTimeout(load, 250))));
  $("skip-weak").addEventListener("change", load);
  load();
  setInterval(load, 5 * 60 * 1000); // pick up new prices while the page is open
})();
