(function () {
  const initialEl = document.getElementById("initial");
  if (!initialEl) return;
  const searchEl = document.getElementById("search");
  const table = document.getElementById("uniques");
  const tbody = table.querySelector("tbody");
  const summaryEl = document.getElementById("summary");
  const warningsEl = document.getElementById("warnings");
  const esc = Items.esc;
  let last = null;
  let sortKey = "chaos";
  let sortDir = -1; // -1 = high to low

  // 1644 -> "1.6k"; below 1,000 keeps up to `d` decimals.
  function price(v, d) {
    if (v == null) return "–";
    if (Math.abs(v) >= 1000) return (v / 1000).toFixed(1).replace(/\.0$/, "") + "k";
    return Number(v).toLocaleString(undefined, { maximumFractionDigits: d });
  }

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

  const sortValue = (u, rate) => {
    if (sortKey === "divines") return u.chaos == null || !rate ? null : u.chaos / rate;
    if (sortKey === "base_type") return (u.base_type + " " + (u.variant || "")).toLowerCase();
    const v = u[sortKey];
    return typeof v === "string" ? v.toLowerCase() : v;
  };

  function render(data) {
    last = data;
    const rate = currentRate(data);
    const q = searchEl.value.trim().toLowerCase();
    const terms = q ? q.split(/\s+/) : [];
    const shown = data.uniques.filter((u) => {
      if (!terms.length) return true;
      const hay = [u.name, u.base_type, u.variant, u.item_class, u.note].join(" ").toLowerCase();
      return terms.every((t) => hay.includes(t));
    });
    shown.sort((a, b) => {
      const x = sortValue(a, rate), y = sortValue(b, rate);
      if (x == null && y == null) return 0;
      if (x == null) return 1; // unpriced always last
      if (y == null) return -1;
      return (x < y ? -1 : x > y ? 1 : 0) * sortDir;
    });

    const total = data.uniques.length;
    summaryEl.textContent =
      (terms.length ? `${shown.length} of ${total} rows` : `${total} rows`) +
      ` · ${data.league} · prices updated ${ago(data.prices_updated_at)}`;
    const warns = [];
    if (data.missing.length) warns.push(`No poe.ninja price for ${data.missing.join(", ")}.`);
    if (data.weak_count) warns.push(`${data.weak_count} price${data.weak_count > 1 ? "s are" : " is"} weak (⚠): too few listings to trust.`);
    warningsEl.innerHTML = warns.map((w) => `<p class="warn">⚠ ${esc(w)}</p>`).join("");

    table.querySelectorAll("th[data-key]").forEach((th) => {
      th.classList.toggle("sorted", th.dataset.key === sortKey);
      th.dataset.dir = th.dataset.key === sortKey ? (sortDir > 0 ? "asc" : "desc") : "";
      th.setAttribute("aria-sort", th.dataset.key === sortKey ? (sortDir > 0 ? "ascending" : "descending") : "none");
    });

    tbody.innerHTML = shown.length
      ? shown
          .map(
            (u) => `<tr class="${u.warnings.length ? "weak-row" : ""}">
        <td>${Items.link(u.item, { warnings: u.warnings })}${u.note ? ` <span class="note-mark" title="${esc(u.note)}">ⓘ</span>` : ""}</td>
        <td>${esc(u.base_type)}${u.variant ? ` <span class="muted small">(${esc(u.variant)})</span>` : ""}</td>
        <td>${esc(u.item_class)}</td>
        <td class="num"><b>${price(u.chaos != null && rate ? u.chaos / rate : null, 1)}</b></td>
        <td class="num">${price(u.chaos, 0)}</td>
        <td class="num">${u.listing_count == null ? "–" : u.listing_count}</td></tr>`
          )
          .join("")
      : `<tr><td colspan="6" class="muted">Nothing matches "${esc(searchEl.value)}".</td></tr>`;
  }

  table.querySelectorAll("th[data-key]").forEach((th) => {
    th.tabIndex = 0;
    const go = () => {
      const key = th.dataset.key;
      if (key === sortKey) sortDir = -sortDir;
      else {
        sortKey = key;
        sortDir = ["name", "base_type", "item_class"].includes(key) ? 1 : -1; // text A-Z, numbers high-low
      }
      render(last);
    };
    th.addEventListener("click", go);
    th.addEventListener("keydown", (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), go()));
  });

  async function refresh() {
    const r = await fetch("/api/tools/t0-uniques");
    if (r.ok) render(await r.json());
  }

  document.addEventListener("divine-rate", () => last && render(last));
  searchEl.addEventListener("input", () => render(last));
  render(JSON.parse(initialEl.textContent));
  setInterval(refresh, 5 * 60 * 1000); // pick up new prices while the page is open
})();
