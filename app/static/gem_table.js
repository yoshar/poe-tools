// Shared by the Gem Corruption and Gem Leveling pages: number formats and a sortable, searchable gem table.
window.GemTable = (function () {
  const ROWS = 50; // rows shown before "show all"

  // 1644 -> "1.6k", like the T0 page.
  function price(v, d = 1) {
    if (v == null) return "–";
    if (Math.abs(v) >= 1000) return (v / 1000).toFixed(1).replace(/\.0$/, "") + "k";
    return Number(v).toLocaleString(undefined, { maximumFractionDigits: Math.abs(v) >= 100 ? 0 : d });
  }
  const pct = (v) => (v == null ? "–" : (Math.abs(v) >= 10 ? price(v * 100) : (v * 100).toFixed(1).replace(/\.0$/, "")) + "%");
  const tone = (v) => (v == null ? "" : v > 0 ? "good" : "bad");
  const signed = (v) => (v == null ? "–" : `<span class="${tone(v)}">${v > 0 ? "+" : ""}${price(v)}</span>`);

  function ago(iso) {
    if (!iso) return "never";
    const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
    if (mins < 1) return "just now";
    if (mins < 90) return mins + " min ago";
    return Math.round(mins / 60) + " h ago";
  }

  // --- sortable, searchable tables ---
  /**
   * Fill the table `id` from a list of gems, with sortable headers (th[data-key]) and a search box.
   * `values(gem)` gives the sort value for each key, `text(gem)` what the search looks in, `row(gem)` the HTML.
   */
  function create(id, { sortKey, columns, values, text, row, visible, searchEl }) {
    const table = document.getElementById(id), tbody = table.querySelector("tbody");
    let key = sortKey, dir = -1, all = false, rows = [];
    function render() {
      const terms = searchEl.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
      const shown = rows.filter((r) => {
        const hay = text(r).toLowerCase();
        return visible(r) && terms.every((t) => hay.includes(t));
      });
      shown.sort((a, b) => {
        const x = values(a)[key], y = values(b)[key];
        if (x == null || y == null) return (x == null) - (y == null); // empty always last
        return (x < y ? -1 : x > y ? 1 : 0) * dir;
      });
      table.querySelectorAll("th[data-key]").forEach((th) => {
        const on = th.dataset.key === key;
        th.classList.toggle("sorted", on);
        th.dataset.dir = on ? (dir > 0 ? "asc" : "desc") : "";
        th.setAttribute("aria-sort", on ? (dir > 0 ? "ascending" : "descending") : "none");
      });
      const cut = all ? shown : shown.slice(0, ROWS);
      tbody.innerHTML =
        cut.map(row).join("") +
        (shown.length > cut.length
          ? `<tr><td colspan="${columns}"><button type="button" class="link show-all">Show all ${shown.length}</button></td></tr>`
          : "") +
        (shown.length ? "" : `<tr><td colspan="${columns}" class="muted">No gems match.</td></tr>`);
    }
    table.querySelectorAll("th[data-key]").forEach((th) => {
      th.tabIndex = 0;
      const go = () => {
        if (th.dataset.key === key) dir = -dir;
        else {
          key = th.dataset.key;
          dir = key === "name" || key === "target" ? 1 : -1;
        }
        render();
      };
      th.addEventListener("click", go);
      th.addEventListener("keydown", (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), go()));
    });
    tbody.addEventListener("click", (e) => {
      if (e.target.closest(".show-all")) {
        all = true;
        render();
      }
    });
    searchEl.addEventListener("input", render);
    return { render, set: (r) => ((rows = r), render()) };
  }

  return { price, pct, signed, ago, create };
})();
