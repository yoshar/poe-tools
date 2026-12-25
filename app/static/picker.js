// A search box that suggests items in a list styled like the rest of the site (instead of the browser's <datalist>).
//
//   const picker = Picker.create(inputEl, { onPick: (name) => ... });
//   picker.set([{ name, icon }, ...]);
//
// The input must be inside a positioned element (class "picker"). Typing still fires the input's own events; onPick
// runs when a suggestion is chosen with the mouse, touch or Enter.
window.Picker = (function () {
  const esc = Items.esc;

  function create(input, { onPick }) {
    const list = document.createElement("div");
    list.id = input.id + "-list";
    list.className = "picker-list";
    list.setAttribute("role", "listbox");
    list.hidden = true;
    input.after(list);
    for (const [k, v] of [["role", "combobox"], ["aria-autocomplete", "list"], ["aria-controls", list.id], ["aria-expanded", "false"]])
      input.setAttribute(k, v);

    let items = [], shown = [], active = -1;

    function matches(text) {
      const query = text.trim().toLowerCase(), terms = query.split(/\s+/).filter(Boolean);
      return items
        .filter((it) => terms.every((t) => it.name.toLowerCase().includes(t)))
        .sort((a, b) => b.name.toLowerCase().startsWith(query) - a.name.toLowerCase().startsWith(query) || a.name.localeCompare(b.name));
    }
    function close() {
      list.hidden = true;
      active = -1;
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
    }
    function open(text) {
      shown = matches(text);
      active = -1;
      input.removeAttribute("aria-activedescendant");
      list.innerHTML = shown.length
        ? shown
            .map(
              (it, i) => `<div class="picker-option" role="option" id="${list.id}-${i}" data-i="${i}" aria-selected="false">${
                it.icon ? `<img src="${esc(it.icon)}" alt="" width="24" height="24" loading="lazy" onerror="this.style.visibility='hidden'">` : ""
              }<span>${esc(it.name)}</span></div>`
            )
            .join("")
        : `<div class="picker-empty">No matches</div>`;
      list.hidden = false;
      list.scrollTop = 0;
      input.setAttribute("aria-expanded", "true");
    }
    function highlight(i) {
      const old = list.querySelector(".active");
      if (old) old.classList.remove("active"), old.setAttribute("aria-selected", "false");
      active = i;
      const el = list.children[i];
      el.classList.add("active");
      el.setAttribute("aria-selected", "true");
      el.scrollIntoView({ block: "nearest" });
      input.setAttribute("aria-activedescendant", el.id);
    }
    function pick(i) {
      input.value = shown[i].name;
      close();
      onPick(shown[i].name);
    }
    // Opening on a gem that's already filled in shows every gem and selects the name, so typing starts a new search.
    function browse() {
      if (!list.hidden || !items.length) return;
      const filled = items.some((it) => it.name === input.value.trim());
      if (filled) input.select();
      open(filled ? "" : input.value);
    }

    input.addEventListener("focus", browse);
    input.addEventListener("click", browse);
    input.addEventListener("input", () => open(input.value));
    input.addEventListener("blur", close);
    input.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        if (list.hidden) browse();
        if (!shown.length || list.hidden) return;
        const step = e.key === "ArrowDown" ? 1 : -1;
        highlight(active < 0 ? (step > 0 ? 0 : shown.length - 1) : (active + step + shown.length) % shown.length);
      } else if (e.key === "Enter" && !list.hidden) {
        e.preventDefault();
        if (active >= 0) pick(active);
        else if (input.value.trim() && shown.length) pick(0);
      } else if (e.key === "Escape" && !list.hidden) {
        e.preventDefault(); // close the list without clearing the box
        close();
      }
    });
    list.addEventListener("mousedown", (e) => e.preventDefault()); // keep the focus in the box
    list.addEventListener("click", (e) => {
      const option = e.target.closest(".picker-option");
      if (option) pick(Number(option.dataset.i));
    });

    return { set: (next) => (items = next) };
  }

  return { create };
})();
