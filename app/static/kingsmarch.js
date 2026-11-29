(function () {
  const initialEl = document.getElementById("initial");
  if (!initialEl) return;
  const esc = Items.esc;
  const valueEl = document.getElementById("value");
  const summaryEl = document.getElementById("summary");
  const verdictEl = document.getElementById("verdict");
  const chartEl = document.getElementById("chart");
  const compareTable = document.getElementById("compare");
  const panelEl = document.getElementById("port-panel");
  const matrixEl = document.getElementById("matrix");
  const tabs = [...document.querySelectorAll(".km-tabs [data-port]")];

  let last = null;
  let selected = new URLSearchParams(location.search).get("port");
  const compareSort = { key: "ev_shipment", dir: -1 };
  const poolSort = { key: "share", dir: -1 };
  let poolQuery = "";

  // ---------------------------------------------------------------- formatting
  // 1644 -> "1.6k"; below 1,000 keeps up to `d` decimals.
  function num(v, d = 0) {
    if (v == null || isNaN(v)) return "–";
    if (Math.abs(v) >= 1000) return (v / 1000).toFixed(1).replace(/\.0$/, "") + "k";
    return Number(v).toLocaleString(undefined, { maximumFractionDigits: d });
  }
  const rate = () => {
    const chip = document.getElementById("divine-rate");
    return (chip && Number(chip.dataset.rate)) || (last && last.chaos_per_divine) || null;
  };
  const divs = (c) => (c == null || !rate() ? null : c / rate());
  // Divines with sensible precision: 0.42, 4.6, 41, 1.6k
  function div(c) {
    const v = divs(c);
    if (v == null) return "–";
    return num(v, v < 1 ? 2 : v < 10 ? 1 : 0);
  }
  const pct = (v, d = 1) => {
    if (v == null) return "–";
    const p = v * 100;
    if (p > 0 && p < 0.1) return "<0.1%";
    return p.toFixed(p >= 10 || d === 0 ? 0 : d) + "%";
  };
  function shortValue(v) {
    if (v >= 1e6) return (v / 1e6).toFixed(v % 1e6 ? 1 : 0).replace(/\.0$/, "") + "m";
    if (v >= 1e3) return Math.round(v / 1e3) + "k";
    return String(v);
  }
  function drops(p) {
    const n = Math.abs(p.drops - Math.round(p.drops)) < 0.05 ? Math.round(p.drops) : p.drops.toFixed(1);
    return `${n} ${p.reward.toLowerCase()}${n == 1 ? "" : "s"}`;
  }
  function ago(iso) {
    if (!iso) return "never";
    const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
    if (mins < 1) return "just now";
    if (mins < 90) return mins + " min ago";
    return Math.round(mins / 60) + " h ago";
  }
  // "4m", "400k", "4,000,000" -> number
  function parseValue(s) {
    const m = String(s).trim().toLowerCase().replace(/[,_\s]/g, "").match(/^(\d+(?:\.\d+)?)([km]?)$/);
    if (!m) return null;
    return Math.round(parseFloat(m[1]) * (m[2] === "m" ? 1e6 : m[2] === "k" ? 1e3 : 1));
  }
  const portSlug = (name) => name.toLowerCase().replace(/\s+/g, "-");
  const port = (name) => last.ports.find((p) => p.name === name);

  function sortRows(rows, sort, value) {
    return rows.slice().sort((a, b) => {
      const x = value(a, sort.key), y = value(b, sort.key);
      if (x == null && y == null) return 0;
      if (x == null) return 1;
      if (y == null) return -1;
      return (x < y ? -1 : x > y ? 1 : 0) * sort.dir;
    });
  }
  function wireSort(table, sort, textKeys, rerender) {
    table.querySelectorAll("th[data-key]").forEach((th) => {
      th.tabIndex = 0;
      const go = () => {
        const key = th.dataset.key;
        if (key === sort.key) sort.dir = -sort.dir;
        else {
          sort.key = key;
          sort.dir = textKeys.includes(key) ? 1 : -1;
        }
        rerender();
      };
      th.addEventListener("click", go);
      th.addEventListener("keydown", (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), go()));
    });
  }
  function markSorted(table, sort) {
    table.querySelectorAll("th[data-key]").forEach((th) => {
      const on = th.dataset.key === sort.key;
      th.classList.toggle("sorted", on);
      th.dataset.dir = on ? (sort.dir > 0 ? "asc" : "desc") : "";
      th.setAttribute("aria-sort", on ? (sort.dir > 0 ? "ascending" : "descending") : "none");
    });
  }

  // ---------------------------------------------------------------- verdict
  function renderVerdict(d) {
    const best = d.best_port && port(d.best_port);
    if (!best) {
      verdictEl.innerHTML = `<p class="warn">⚠ No runegraft or tattoo prices yet, so there's nothing to compare.</p>`;
      return;
    }
    const second = d.ports.filter((p) => p !== best).sort((a, b) => b.ev_shipment - a.ev_shipment)[0];
    const lead = second && second.ev_shipment ? best.ev_shipment / second.ev_shipment : null;
    const topShare = best.ev_shipment ? best.ev_shipment_from_top / best.ev_shipment : 0;
    const warns = [];
    const missing = d.ports.flatMap((p) => p.missing);
    if (missing.length) warns.push(`No poe.ninja price for ${[...new Set(missing)].join(", ")}, so they count as 0.`);
    if (best.weak_share > 0.2)
      warns.push(`${pct(best.weak_share, 0)} of ${best.name}'s value comes from thinly traded prices (⚠).`);
    if (topShare > 0.5)
      warns.push(
        `Most of ${best.name}'s value (${pct(topShare, 0)}) comes from one item, ${best.top.name}. If it drops rarer than its weight says, the answer changes.`
      );
    verdictEl.innerHTML = `
      <div class="km-verdict">
        <div class="km-verdict-main">
          <div class="callout-label">Best port for a ${esc(shortValue(d.shipment_value))} shipment</div>
          <div class="km-verdict-port"><button type="button" class="link km-portlink" data-port="${esc(best.name)}">${esc(best.name)}</button>
            <span class="muted">${esc(best.reward)}s · ${esc(best.attribute)}</span></div>
          <div class="small muted">${lead ? `${lead.toFixed(1)}x the next best, ${esc(second.name)}` : ""}</div>
        </div>
        <dl class="stats km-stats">
          <div><dt>Expected</dt><dd>${div(best.ev_shipment)} <small>div</small></dd></div>
          <div><dt>Typical shipment</dt><dd>${div(best.typical)} <small>div</small></dd></div>
          <div><dt>Good day (1 in 10)</dt><dd>${div(best.high)} <small>div</small></dd></div>
          <div><dt>You get</dt><dd>${esc(drops(best))}</dd></div>
        </dl>
      </div>
      ${warns.map((w) => `<p class="warn">⚠ ${esc(w)}</p>`).join("")}`;
  }

  // ---------------------------------------------------------------- port comparison chart
  function renderChart(d) {
    const max = Math.max(...d.ports.map((p) => Math.max(p.ev_shipment, p.high)), 1);
    const x = (c) => `${Math.min(100, (c / max) * 100).toFixed(2)}%`;
    const ranked = d.ports.slice().sort((a, b) => b.ev_shipment - a.ev_shipment);
    chartEl.innerHTML = ranked
      .map((p) => {
        const rest = p.ev_shipment - p.ev_shipment_from_top;
        const tip = [
          `${p.name}: ${drops(p)}`,
          `Expected ${div(p.ev_shipment)} div (${div(p.ev_shipment_from_top)} of it from ${p.top ? p.top.name : "the top item"})`,
          `Typical ${div(p.typical)} div · 80% of shipments between ${div(p.low)} and ${div(p.high)} div`,
          p.min_risk ? `Includes ${pct(p.min_risk, 0)} minimum risk` : "",
        ]
          .filter(Boolean)
          .join("\n");
        const top = p.top
          ? `best drop ${Items.link(p.top.item, { warnings: p.top.warnings })} <b>${div(p.top.chaos)} div</b>,
             ${pct(p.top.chance_in_shipment, 0)} chance per shipment`
          : "no prices";
        return `<div class="km-row${p.name === selected ? " selected" : ""}${p.name === d.best_port ? " best" : ""}">
          <button type="button" class="km-row-name" data-port="${esc(p.name)}" aria-label="Show ${esc(p.name)} below">
            <b>${esc(p.name)}</b>
            <span class="small muted">${esc(p.reward)}s · ${esc(p.attribute.slice(0, 3))}${p.min_risk ? ` · ${pct(p.min_risk, 0)} risk` : ""}</span>
          </button>
          <div class="km-row-plot">
            <div class="km-track" title="${esc(tip)}" role="img" aria-label="${esc(tip)}">
              <div class="km-bar">
                <span class="seg seg-rest" style="width:${x(rest)}"></span><span class="seg seg-top" style="width:${x(p.ev_shipment_from_top)}"></span>
              </div>
              <span class="km-range" style="left:${x(p.low)};width:calc(${x(p.high)} - ${x(p.low)})"></span>
              <span class="km-mid" style="left:${x(p.typical)}"></span>
            </div>
            <div class="km-row-meta small">${esc(drops(p))} · ${top}</div>
          </div>
          <div class="km-row-value"><b>${div(p.ev_shipment)}</b> <span class="small muted">div</span></div>
        </div>`;
      })
      .join("");
  }

  function renderCompare(d) {
    const tbody = compareTable.querySelector("tbody");
    markSorted(compareTable, compareSort);
    const val = (p, k) => (k === "top_chance" ? (p.top ? p.top.chance_in_shipment : null) : p[k]);
    tbody.innerHTML = sortRows(d.ports, compareSort, val)
      .map(
        (p) => `<tr><td><button type="button" class="link" data-port="${esc(p.name)}">${esc(p.name)}</button></td>
        <td>${esc(p.reward)}s (${esc(p.attribute.slice(0, 3))})</td>
        <td class="num">${num(p.drops, 1)}</td><td class="num"><b>${div(p.ev_shipment)}</b></td>
        <td class="num">${div(p.typical)}</td><td class="num">${div(p.high)}</td>
        <td class="num">${div(p.ev_per_million)}</td><td class="num">${num(p.ev_per_drop, 1)}</td>
        <td class="num">${p.top ? pct(p.top.chance_in_shipment, 0) : "–"}</td></tr>`
      )
      .join("");
  }

  // ---------------------------------------------------------------- one port in detail
  function renderPanel(d) {
    const p = port(selected) || port(d.best_port) || d.ports[0];
    selected = p.name;
    tabs.forEach((t) => {
      const on = t.dataset.port === p.name;
      t.setAttribute("aria-selected", on ? "true" : "false");
      t.classList.toggle("active", on);
    });
    const r = rate();
    const maxShare = Math.max(...p.pool.map((i) => i.ev_share), 0.0001);
    const maxChance = Math.max(...p.pool.map((i) => i.chance), 0.0001);
    const terms = poolQuery.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const shown = p.pool.filter((i) => terms.every((t) => (i.name + " " + i.effect).toLowerCase().includes(t)));
    const val = (i, k) =>
      k === "name" ? i.name.toLowerCase() : k === "share" ? i.ev_share : k === "chaos" || k === "div" ? i.chaos : i[k];
    const rows = sortRows(shown, poolSort, val)
      .map(
        (i) => `<tr class="${i.warnings.length ? "weak-row" : ""}">
          <td>${Items.link(i.item, { warnings: i.warnings })}${i.note ? ` <span class="note-mark" title="${esc(i.note)}">ⓘ</span>` : ""}
            <div class="small muted km-effect">${esc(i.effect).replace(/\n/g, " · ")}</div></td>
          <td class="num km-barcell"><span class="minibar" style="width:${((i.chance / maxChance) * 100).toFixed(1)}%"></span><span>${pct(i.chance)}</span></td>
          <td class="num"><b>${div(i.chaos)}</b></td>
          <td class="num">${num(i.chaos, 1)}</td>
          <td class="num km-barcell"><span class="minibar minibar-value" style="width:${((i.ev_share / maxShare) * 100).toFixed(1)}%"></span><span>${pct(i.ev_share)}</span></td>
          <td class="num">${i.volume_chaos == null ? "–" : num(i.volume_chaos)}</td></tr>`
      )
      .join("");
    const quota = p.quota_uniques
      .map(
        (u) => `<li>${Items.link(u.item, { warnings: u.warnings })} <span class="muted small">level ${u.level}+</span>
          <b class="km-right">${u.chaos == null ? "–" : div(u.chaos) + " div"}</b></li>`
      )
      .join("");
    const gear = p.gear
      .map((g) => `<li><span>${esc(g.crop)}</span><span class="muted">${esc(g.reward)}</span></li>`)
      .join("");
    panelEl.innerHTML = `
      <div class="km-panel" role="tabpanel" aria-label="${esc(p.name)}">
        <dl class="stats">
          <div><dt>Expected per shipment</dt><dd>${div(p.ev_shipment)} <small>div · ${esc(drops(p))}</small></dd></div>
          <div><dt>Average ${esc(p.reward.toLowerCase())}</dt><dd>${num(p.ev_per_drop, 1)}c <small>${div(p.ev_per_drop)} div</small></dd></div>
          <div><dt>Average without the best drop</dt><dd>${num(p.ev_per_drop_without_top, 1)}c <small>if ${p.top ? esc(p.top.name.replace(/^(Runegraft|Tattoo) of (the )?/, "")) : "it"} were worth 0</small></dd></div>
          <div><dt>Per 1m value</dt><dd>${div(p.ev_per_million)} <small>div, up to ${esc(shortValue(p.cap_value))} (${p.cap} cap)</small></dd></div>
        </dl>
        ${p.min_risk ? `<p class="small muted">${esc(p.name)} always keeps at least ${pct(p.min_risk, 0)} risk, already taken off these values.</p>` : ""}
        <div class="km-side">
          <div><h3>Gear from crops</h3><ul class="km-list">${gear}</ul></div>
          <div><h3>Port quota uniques</h3><ul class="km-list km-quota">${quota}</ul>
            <p class="small muted">Finishing ${esc(p.name)}'s quota can give one of these.</p>
            <h3>Currency from ores and bars</h3>
            <p class="small">Same at every port. More ore and bars mean more and rarer currency, up to 800 items.</p></div>
        </div>
        <h3>${esc(p.reward)}s from ${esc(p.name)} (${p.pool.length})</h3>
        <div class="controls"><label for="pool-search">Search
          <input type="search" id="pool-search" placeholder="Name or effect…" value="${esc(poolQuery)}"></label></div>
        <div class="table-wrap">
        <table id="pool" class="sortable">
          <thead><tr>
            <th data-key="name">${esc(p.reward)}</th><th data-key="chance" class="num">Drop chance</th>
            <th data-key="div" class="num">Price (div)</th><th data-key="chaos" class="num">Price (c)</th>
            <th data-key="share" class="num">Share of value</th><th data-key="volume_chaos" class="num">Traded / day (c)</th>
          </tr></thead>
          <tbody>${rows || `<tr><td colspan="6" class="muted">Nothing matches "${esc(poolQuery)}".</td></tr>`}</tbody>
        </table>
        </div>
      </div>`;
    const table = document.getElementById("pool");
    markSorted(table, poolSort);
    wireSort(table, poolSort, ["name"], () => renderPanel(last));
    const search = document.getElementById("pool-search");
    search.addEventListener("input", () => {
      poolQuery = search.value;
      const pos = search.selectionStart;
      renderPanel(last);
      const again = document.getElementById("pool-search");
      again.focus();
      again.setSelectionRange(pos, pos);
    });
  }

  // ---------------------------------------------------------------- resource x port matrix
  function renderMatrix(d) {
    const ports = d.ports;
    const col = (p) => (p.name === selected ? ' class="sel"' : "");
    const head = `<thead>
      <tr><th rowspan="2">You send</th><th rowspan="2" class="num">Value each</th>
        <th colspan="3" class="grp">Runegraft ports</th><th colspan="3" class="grp">Tattoo ports</th></tr>
      <tr>${ports.map((p) => `<th${col(p)}><button type="button" class="link" data-port="${esc(p.name)}">${esc(p.name)}</button></th>`).join("")}</tr>
    </thead>`;
    const every = `<tr class="km-every"><th scope="row">Any crop, ore or bar</th><td class="num muted">its value</td>
      ${ports.map((p) => `<td${col(p)}>${esc(p.reward)}s (${esc(p.attribute.slice(0, 3))})<div class="small muted">1 per ${esc(shortValue(p.value_per_drop))}, max ${p.cap}</div></td>`).join("")}</tr>`;
    const crops = d.crops
      .map(
        (c) => `<tr><th scope="row">${esc(c.name)}</th><td class="num">${c.value}</td>
        ${ports.map((p) => `<td${col(p)}>${esc(c.rewards[p.name])}</td>`).join("")}</tr>`
      )
      .join("");
    const ores = d.ores
      .map(
        (o, i) => `<tr><th scope="row">${esc(o.name)} <span class="muted small">ore / bar</span></th>
        <td class="num">${o.ore_value} / <b>${o.bar_value}</b> <span class="small muted">${o.bar_ratio.toFixed(1)}x</span></td>
        ${i === 0 ? `<td colspan="${ports.length}" rowspan="${d.ores.length}" class="km-currency">Currency at every port.<br><span class="small muted">The more ore and bars, the more and rarer the currency (up to Mirror Shards). Bars count more than ore.</span></td>` : ""}</tr>`
      )
      .join("");
    const dust = `<tr><th scope="row">Thaumaturgic Dust</th><td class="num muted">wildcard</td>
      <td colspan="${ports.length}" class="muted">Adds to the gear and currency of what you send. Never adds runegrafts or tattoos.</td></tr>`;
    matrixEl.innerHTML = `${head}<tbody>${every}
      <tr class="km-sub"><th colspan="${ports.length + 2}">Crops: gear rewards</th></tr>${crops}
      <tr class="km-sub"><th colspan="${ports.length + 2}">Ores and bars</th></tr>${ores}${dust}</tbody>`;
  }

  // ---------------------------------------------------------------- wiring
  function render(d) {
    last = d;
    if (!port(selected)) selected = d.best_port || d.ports[0].name;
    valueEl.value = Number(d.shipment_value).toLocaleString("en-US");
    document.querySelectorAll(".km-presets [data-value]").forEach((b) =>
      b.classList.toggle("active", Number(b.dataset.value) === d.shipment_value)
    );
    summaryEl.textContent = `${d.league} · prices updated ${ago(d.prices_updated_at)}`;
    renderVerdict(d);
    renderChart(d);
    renderCompare(d);
    renderPanel(d);
    renderMatrix(d);
  }

  function select(name, scroll) {
    selected = name;
    syncUrl();
    renderChart(last);
    renderPanel(last);
    renderMatrix(last);
    if (scroll) document.getElementById("port-heading").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function syncUrl() {
    const params = new URLSearchParams();
    if (last && last.shipment_value !== 4000000) params.set("value", last.shipment_value);
    if (selected) params.set("port", selected);
    const qs = params.toString();
    history.replaceState(null, "", "/tools/kingsmarch" + (qs ? "?" + qs : ""));
  }

  let seq = 0;
  let timer = null;
  async function refresh(value) {
    const v = value ?? parseValue(valueEl.value) ?? last.shipment_value;
    const clamped = Math.min(last.max_shipment, Math.max(last.min_shipment, v));
    const mine = ++seq;
    const r = await fetch("/api/tools/kingsmarch?value=" + clamped);
    if (!r.ok || mine !== seq) return;
    render(await r.json());
    syncUrl();
  }

  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-port]");
    if (b && last) select(b.dataset.port, !b.closest(".km-tabs"));
  });
  document.querySelectorAll(".km-presets [data-value]").forEach((b) =>
    b.addEventListener("click", () => refresh(Number(b.dataset.value)))
  );
  valueEl.addEventListener("input", () => {
    clearTimeout(timer);
    if (parseValue(valueEl.value) != null) timer = setTimeout(() => refresh(), 400);
  });
  valueEl.addEventListener("blur", () => last && (valueEl.value = Number(last.shipment_value).toLocaleString("en-US")));
  document.getElementById("controls").addEventListener("submit", (e) => {
    e.preventDefault();
    refresh();
  });
  // Arrow keys between port tabs.
  document.querySelector(".km-tabs").addEventListener("keydown", (e) => {
    if (!["ArrowLeft", "ArrowRight"].includes(e.key)) return;
    const i = tabs.findIndex((t) => t.dataset.port === selected);
    const next = tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
    select(next.dataset.port, false);
    next.focus();
  });
  wireSort(compareTable, compareSort, ["name", "reward"], () => renderCompare(last));
  document.addEventListener("divine-rate", () => last && render(last));

  render(JSON.parse(initialEl.textContent));
  setInterval(() => refresh(last.shipment_value), 5 * 60 * 1000); // pick up new prices while the page is open
})();
