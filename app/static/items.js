// Shared item display for every tool page: icon + wiki link + PoE-style hover tooltip.
//
// Usage from a page script:
//   cell.innerHTML = Items.link(item, { warnings: ["..."] });
// where `item` is the JSON from app/items.py `item_view()`:
//   { name, base_type, icon, wiki_url, details: { implicit, explicit, mutated, flavour, level_required, stack_size } }
//   (for a gem: details: { gem: { max_level, tags, props, requires, description, stats, quality } })
//   (for a divination card: details: { card: { art, stack_size, reward } }, `reward` a list of lines)
//
// Server-rendered pages can use the Jinja macro in templates/_items.html instead. Either way, any element
// with a data-item attribute anywhere on the page gets the tooltip; no per-page setup is needed.
window.Items = (function () {
  const esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
  const lines = (arr, cls) => (arr || []).map((t) => `<div class="${cls}">${esc(t).replace(/\n/g, "<br>")}</div>`).join("");

  function warnBadge(warnings) {
    if (!warnings || !warnings.length) return "";
    return `<span class="warn-badge" title="${esc(warnings.join("\n"))}" aria-label="Weak price">⚠</span>`;
  }

  /** Icon + name linking to the wiki, with a tooltip, plus an optional warning badge. */
  function link(item, opts = {}) {
    const payload = esc(JSON.stringify({ name: item.name, base_type: item.base_type, details: item.details }));
    const icon = item.icon
      ? `<img class="item-icon" src="${esc(item.icon)}" alt="" width="28" height="28" loading="lazy" onerror="this.style.visibility='hidden'">`
      : `<span class="item-icon"></span>`;
    const href = item.wiki_url ? ` href="${esc(item.wiki_url)}" target="_blank" rel="noopener"` : "";
    return `<span class="item-cell"><a class="item-link"${href} data-item="${payload}">${icon}<span class="item-name">${esc(
      item.name
    )}</span></a>${warnBadge(opts.warnings)}</span>`;
  }

  // Gem tooltip, in the game's order. `gem` is `details.gem`, see gem_item() in app/tools/gems.py.
  function gemHtml(name, gem) {
    const prop = (k, v) => `<div class="tt-prop">${esc(k)}: <b>${esc(v)}</b></div>`;
    const parts = [
      (gem.tags ? `<div class="tt-prop">${esc(gem.tags)}</div>` : "") +
        prop("Level", `${gem.max_level} (Max)`) +
        (gem.props || []).map(([k, v]) => prop(k, v)).join(""),
    ];
    if (gem.requires) parts.push(`<div class="tt-prop">Requires <b>${esc(gem.requires)}</b></div>`);
    if (gem.description) parts.push(lines([gem.description], "tt-desc"));
    if (gem.stats) parts.push(lines(gem.stats, "tt-mod"));
    if (gem.quality) parts.push(`<div class="tt-prop">Additional effects from 20% quality:</div>` + lines(gem.quality, "tt-mod"));
    return `<div class="tt-header"><div class="tt-name">${esc(name)}</div></div>
      <div class="tt-body">${parts.join('<div class="tt-sep"></div>')}</div>`;
  }

  // Divination card, laid out like the card in the game. The picture has a fixed size, so the tooltip doesn't jump.
  function cardHtml(name, card) {
    const art = card.art
      ? `<div class="tt-art"><img src="${esc(card.art)}" alt="" width="237" height="170" onerror="this.parentNode.remove()"></div>`
      : "";
    const stack = card.stack_size ? `<div class="tt-prop">Stack Size: <b>${esc(card.stack_size)}</b></div>` : "";
    return `<div class="tt-card-name">${esc(name)}</div>${art}<div class="tt-body">${stack}${lines(card.reward, "tt-reward")}</div>`;
  }

  function tooltipHtml(item) {
    const d = item.details || {};
    if (d.card) return cardHtml(item.name, d.card);
    if (d.gem) return gemHtml(item.name, d.gem);
    const parts = [];
    if (d.stack_size) parts.push(`<div class="tt-prop">Stack Size: <b>${esc(d.stack_size)}</b></div>`);
    if (d.level_required) parts.push(`<div class="tt-prop">Requires Level <b>${esc(d.level_required)}</b></div>`);
    if (d.implicit && d.implicit.length) parts.push(lines(d.implicit, "tt-mod"));
    const mods = lines(d.explicit, "tt-mod") + lines(d.mutated, "tt-mod tt-mutated");
    if (mods) parts.push(mods);
    if (d.flavour) parts.push(`<div class="tt-flavour">${esc(d.flavour).replace(/\n/g, "<br>")}</div>`);
    if (!parts.length) parts.push(`<div class="tt-prop">No mod data from poe.ninja yet.</div>`);
    return `<div class="tt-header"><div class="tt-name">${esc(item.name)}</div><div class="tt-base">${esc(item.base_type)}</div></div>
      <div class="tt-body">${parts.join('<div class="tt-sep"></div>')}</div>`;
  }

  // One tooltip element for the whole page, wired up once by event delegation.
  function init() {
    const tip = document.createElement("div");
    tip.className = "item-tooltip";
    tip.setAttribute("role", "tooltip");
    tip.hidden = true;
    document.body.appendChild(tip);
    let current = null;

    function place(x, y) {
      const pad = 14, w = tip.offsetWidth, h = tip.offsetHeight;
      let left = x + pad, top = y + pad;
      if (left + w > window.innerWidth - 8) left = Math.max(8, x - w - pad);
      if (top + h > window.innerHeight - 8) top = Math.max(8, window.innerHeight - h - 8);
      tip.style.left = left + "px";
      tip.style.top = top + "px";
    }
    function show(el, x, y) {
      let item;
      try { item = JSON.parse(el.dataset.item); } catch (e) { return; }
      current = el;
      tip.innerHTML = tooltipHtml(item);
      tip.classList.toggle("gem", !!(item.details && item.details.gem));
      tip.classList.toggle("divcard", !!(item.details && item.details.card));
      tip.hidden = false;
      place(x, y);
    }
    function hide() { current = null; tip.hidden = true; }

    document.addEventListener("mouseover", (e) => {
      const el = e.target.closest && e.target.closest("[data-item]");
      if (el && el !== current) show(el, e.clientX, e.clientY);
    });
    document.addEventListener("mousemove", (e) => { if (current) place(e.clientX, e.clientY); });
    document.addEventListener("mouseout", (e) => {
      const el = e.target.closest && e.target.closest("[data-item]");
      if (el && !el.contains(e.relatedTarget)) hide();
    });
    document.addEventListener("focusin", (e) => {
      const el = e.target.closest && e.target.closest("[data-item]");
      if (el) { const r = el.getBoundingClientRect(); show(el, r.left, r.bottom); }
    });
    document.addEventListener("focusout", hide);
    window.addEventListener("scroll", hide, { passive: true });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();

  // Pick up new prices while a page is open. Prices change every 30 minutes. A tab nobody looks at doesn't ask, so that a
  // forgotten one doesn't keep the hosted app and its database awake; it catches up when it's looked at again.
  function keepFresh(load, minutes = 15) {
    let last = Date.now();
    const check = () => {
      if (document.hidden || Date.now() - last < minutes * 60 * 1000) return;
      last = Date.now();
      load();
    };
    setInterval(check, 60 * 1000);
    document.addEventListener("visibilitychange", check);
  }

  return { link, warnBadge, tooltipHtml, esc, keepFresh };
})();
