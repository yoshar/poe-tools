(function () {
  const initialEl = document.getElementById("initial");
  if (!initialEl) return;
  const minEl = document.getElementById("min_div");
  const tbody = document.querySelector("#uniques tbody");
  const summaryEl = document.getElementById("summary");
  const warningsEl = document.getElementById("warnings");
  const esc = Items.esc;
  let last = null;

  const num = (v, d) => (v == null ? "–" : Number(v).toLocaleString(undefined, { maximumFractionDigits: d }));

  function ago(iso) {
    if (!iso) return "never";
    const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
    if (mins < 1) return "just now";
    if (mins < 90) return mins + " min ago";
    return Math.round(mins / 60) + " h ago";
  }

  // Divines follow the nav bar's rate, so they move when you refresh it.
  const currentRate = (data) => {
    const chip = document.getElementById("divine-rate");
    return (chip && Number(chip.dataset.rate)) || data.chaos_per_divine;
  };

  function render(data) {
    last = data;
    const rate = currentRate(data);
    const n = data.uniques.length;
    summaryEl.textContent =
      `${n} unique${n === 1 ? "" : "s"} worth ${num(data.min_divines, 2)} div or more in ${data.league}` +
      ` · prices updated ${ago(data.prices_updated_at)}`;
    const warns = [];
    if (!data.chaos_per_divine) warns.push("No divine rate yet, so the list can't be filtered. Try again after the next poe.ninja fetch.");
    if (data.weak_count) warns.push(`${data.weak_count} price${data.weak_count > 1 ? "s are" : " is"} weak (⚠): too few listings to trust.`);
    warningsEl.innerHTML = warns.map((w) => `<p class="warn">⚠ ${esc(w)}</p>`).join("");

    tbody.innerHTML = n
      ? data.uniques
          .map(
            (u) => `<tr class="${u.warnings.length ? "weak-row" : ""}">
        <td>${Items.link(u.item, { warnings: u.warnings })}</td>
        <td>${esc(u.base_type)}${u.variant ? ` <span class="muted small">(${esc(u.variant)})</span>` : ""}</td>
        <td>${esc(u.category)}</td>
        <td class="num"><b>${num(rate ? u.chaos / rate : u.divines, 1)}</b></td>
        <td class="num">${num(u.chaos, 0)}</td>
        <td class="num">${u.listing_count == null ? "–" : u.listing_count}</td></tr>`
          )
          .join("")
      : `<tr><td colspan="6" class="muted">No uniques at or above this price.</td></tr>`;
  }

  let timer = null;
  let seq = 0;
  async function refresh() {
    const params = new URLSearchParams();
    const v = minEl.value.trim();
    if (v !== "" && Number(v) !== Number(minEl.dataset.default)) params.set("min_div", v);
    const qs = params.toString();
    history.replaceState(null, "", "/tools/t0-uniques" + (qs ? "?" + qs : ""));
    const mine = ++seq;
    const r = await fetch("/api/tools/t0-uniques?" + params);
    if (!r.ok || mine !== seq) return;
    render(await r.json());
  }
  const soon = () => {
    clearTimeout(timer);
    timer = setTimeout(refresh, 250);
  };

  document.addEventListener("divine-rate", () => last && render(last));
  minEl.addEventListener("input", soon);
  document.getElementById("reset").addEventListener("click", () => {
    minEl.value = minEl.dataset.default;
    refresh();
  });
  document.getElementById("controls").addEventListener("submit", (e) => {
    e.preventDefault();
    refresh();
  });

  render(JSON.parse(initialEl.textContent));
  setInterval(refresh, 5 * 60 * 1000); // pick up new prices while the page is open
})();
