// Divine rate chip in the nav bar. Other tools listen for the "divine-rate" event to recalculate.
(function () {
  const chip = document.getElementById("divine-rate");
  if (!chip) return;
  const valueEl = document.getElementById("divine-rate-value");

  function ago(iso) {
    if (!iso) return "never";
    const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
    if (mins < 1) return "just now";
    if (mins < 90) return mins + " min ago";
    return Math.round(mins / 60) + " h ago";
  }
  function setTitle() {
    chip.title = "Divine rate from poe.ninja, updated " + ago(chip.dataset.updated) + ". Click to refresh.";
  }
  setTitle();

  chip.addEventListener("click", async () => {
    if (chip.classList.contains("loading")) return;
    chip.classList.add("loading");
    try {
      const r = await fetch("/api/divine-rate/refresh", { method: "POST" });
      if (!r.ok) throw new Error(await r.text());
      const d = await r.json();
      if (d.chaos_per_divine) {
        chip.dataset.rate = d.chaos_per_divine;
        valueEl.textContent = Number(d.chaos_per_divine).toFixed(1);
      }
      chip.dataset.updated = d.updated_at || "";
      setTitle();
      document.dispatchEvent(new CustomEvent("divine-rate", { detail: d }));
    } catch (e) {
      chip.title = "Couldn't refresh the divine rate. Try again in a moment.";
    } finally {
      chip.classList.remove("loading");
    }
  });
})();
