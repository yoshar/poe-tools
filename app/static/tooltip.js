// PoE-style item tooltip, shown on hover/focus of any element with a data-item attribute (JSON).
window.ItemTooltip = (function () {
  const esc = (s) => String(s).replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
  const lines = (arr, cls) => (arr || []).map((t) => `<div class="${cls}">${esc(t).replace(/\n/g, "<br>")}</div>`).join("");

  function html(item) {
    const d = item.details || {};
    const parts = [];
    if (d.level_required) parts.push(`<div class="tt-prop">Requires Level <b>${esc(d.level_required)}</b></div>`);
    if (d.implicit && d.implicit.length) parts.push(lines(d.implicit, "tt-mod"));
    const mods = lines(d.explicit, "tt-mod") + lines(d.mutated, "tt-mod tt-mutated");
    if (mods) parts.push(mods);
    if (d.flavour) parts.push(`<div class="tt-flavour">${esc(d.flavour).replace(/\n/g, "<br>")}</div>`);
    if (!parts.length) parts.push(`<div class="tt-prop">No mod data from poe.ninja yet.</div>`);
    return `<div class="tt-header"><div class="tt-name">${esc(item.name)}</div><div class="tt-base">${esc(item.base_type || "")}</div></div>
      <div class="tt-body">${parts.join('<div class="tt-sep"></div>')}</div>`;
  }

  function attach(root, tip) {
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
      current = el;
      tip.innerHTML = html(JSON.parse(el.dataset.item));
      tip.hidden = false;
      place(x, y);
    }
    function hide() { current = null; tip.hidden = true; }
    root.addEventListener("mouseover", (e) => {
      const el = e.target.closest("[data-item]");
      if (el && el !== current) show(el, e.clientX, e.clientY);
    });
    root.addEventListener("mousemove", (e) => { if (current) place(e.clientX, e.clientY); });
    root.addEventListener("mouseout", (e) => {
      const el = e.target.closest("[data-item]");
      if (el && !el.contains(e.relatedTarget)) hide();
    });
    root.addEventListener("focusin", (e) => {
      const el = e.target.closest("[data-item]");
      if (el) { const r = el.getBoundingClientRect(); show(el, r.left, r.bottom); }
    });
    root.addEventListener("focusout", hide);
    window.addEventListener("scroll", hide, { passive: true });
  }
  return { attach };
})();
