// Times are in UTC until this turns them into the reader's own, with how long ago or how soon.
(() => {
  const rel = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
  const ago = (d) => {
    const min = Math.round((d - Date.now()) / 60000);
    if (Math.abs(min) < 60) return rel.format(min, "minute");
    if (Math.abs(min) < 48 * 60) return rel.format(Math.round(min / 60), "hour");
    return rel.format(Math.round(min / 1440), "day");
  };
  for (const t of document.querySelectorAll("time[datetime]")) {
    const d = new Date(t.dateTime);
    t.title = t.textContent;
    t.textContent = `${d.toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })} (${ago(d)})`;
  }
})();
