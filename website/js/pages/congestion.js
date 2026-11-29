/* Congestion Review: hourly windows per platform, scored and flagged for staff review. */
PAGES.congestion = {
  title: "Congestion Review",
  filters: true,
  state: { flaggedOnly: true },
  async render(box, filters) {
    const [all, defaults] = await Promise.all([api.get("/congestion", filters), api.get("/congestion/rules")]);
    const rules = { ...defaults, ...(App.customRules || {}) };   // thresholds used for the latest run
    const flagged = all.windows.filter(w => w.is_flagged);
    const byPlatform = {};
    flagged.forEach(w => { byPlatform[w.platform_id] = (byPlatform[w.platform_id] || 0) + 1; });
    const busiest = Object.entries(byPlatform).sort((a, b) => b[1] - a[1])[0];
    const avgScore = flagged.length ? flagged.reduce((s, w) => s + w.congestion_score, 0) / flagged.length : 0;

    box.innerHTML = `
      ${pageHeader("Congestion Review", `Each platform is checked in ${rules.window_minutes}-minute windows. A window scoring ${rules.flag_score} or more is flagged for review.`,
        `<button class="btn btn-light" id="rules-btn">Thresholds</button><a class="btn btn-light" href="${api.url("/reports/congestion")}">Download CSV</a>`)}
      ${kpis([
        { label: "Windows analysed", value: fmt.num(all.windows.length) },
        { label: "Flagged for review", value: fmt.num(flagged.length), tone: flagged.length ? "bad" : "good" },
        { label: "Average flagged score", value: fmt.num(avgScore, 0), note: "Out of 100" },
        { label: "Most flagged platform", value: busiest ? `Platform ${busiest[0]}` : "–", note: busiest ? `${busiest[1]} windows` : "" },
      ])}
      ${card("When and where congestion builds", heatmap(all.heatmap), { sub: "Average congestion score by platform and hour of the day (darker = more congested)" })}
      <section class="card"><div class="card-head"><div><h2>Windows for review</h2><p>Why each window scored, highest first</p></div>
        <div class="chips"><button class="chip ${this.state.flaggedOnly ? "on" : ""}" data-f="1">Flagged only</button>
        <button class="chip ${this.state.flaggedOnly ? "" : "on"}" data-f="0">All windows</button></div></div>
        <div class="card-body" id="w-table"></div></section>`;

    const draw = () => {
      const rows = (this.state.flaggedOnly ? flagged : all.windows).slice().sort((a, b) => b.congestion_score - a.congestion_score).slice(0, 150);
      document.getElementById("w-table").innerHTML = table([
        { label: "Window", render: w => `<b class="nowrap">${fmt.day(w.window_start)}</b><div class="sub">${fmt.time(w.window_start)}–${fmt.time(w.window_end)}</div>` },
        { label: "Platform", render: w => `Platform ${w.platform_id}` },
        { label: "Score", render: w => `<div class="scorebar"><div style="width:${w.congestion_score}%" class="${w.congestion_score >= rules.flag_score ? "hot" : ""}"></div><span>${Math.round(w.congestion_score)}</span></div>` },
        { key: "train_count", label: "Trains", align: "num" },
        { label: "Passengers", align: "num", render: w => fmt.num(w.passenger_volume) },
        { key: "overlap_count", label: "Overlaps", align: "num" },
        { label: "Avg dwell", align: "num", render: w => fmt.min(w.avg_dwell_min) },
        { label: "Reasons", render: w => esc(w.reasons || "–") },
      ], rows, { empty: "No windows in this selection." });
    };
    box.querySelectorAll("[data-f]").forEach(b => b.addEventListener("click", () => {
      this.state.flaggedOnly = b.dataset.f === "1";
      box.querySelectorAll("[data-f]").forEach(x => x.classList.toggle("on", x === b)); draw();
    }));
    document.getElementById("rules-btn").addEventListener("click", () => rulesModal(rules));
    draw();
  },
};

function heatmap(cells) {
  if (!cells.length) return `<div class="empty">No windows to show.</div>`;
  const hours = [...new Set(cells.map(c => c.hour))].sort((a, b) => a - b);
  const platforms = [...new Set(cells.map(c => c.platform_id))].sort((a, b) => a - b);
  const value = {}; cells.forEach(c => { value[`${c.platform_id}-${c.hour}`] = c.congestion_score; });
  const shade = (v) => {
    if (v === undefined) return "background:#f4f6fa";
    const t = Math.min(v / 70, 1);
    const light = 95 - t * 52;
    return `background:hsl(22 90% ${light}%);color:${light < 62 ? "#fff" : "#4a2a12"}`;
  };
  return `<div class="heatmap" style="grid-template-columns:90px repeat(${hours.length},minmax(30px,1fr))">
    <div></div>${hours.map(h => `<div class="hm-h">${String(h).padStart(2, "0")}</div>`).join("")}
    ${platforms.map(p => `<div class="hm-p">Platform ${p}</div>${hours.map(h => {
      const v = value[`${p}-${h}`];
      return `<div class="hm-c" style="${shade(v)}" title="Platform ${p}, ${fmt.hour(h)}: ${v === undefined ? "no trains" : "score " + v}">${v === undefined ? "" : Math.round(v)}</div>`;
    }).join("")}`).join("")}</div>
    <div class="hm-legend"><span>Low</span><div></div><span>High</span></div>`;
}

function rulesModal(rules) {
  const fields = [
    ["window_minutes", "Window length (minutes)", 15, 240], ["high_passengers", "High passenger volume (people)", 0],
    ["long_dwell_minutes", "Long dwell (minutes)", 0], ["high_train_count", "Many trains in window", 1],
    ["high_delay_minutes", "High delay (minutes)", 0], ["flag_score", "Flag for review at score", 0, 100],
  ];
  const body = Modal.open("Congestion thresholds", `
    <p class="muted">Points: platform overlap ${rules.overlap_points}, high passengers ${rules.high_passengers_points},
      long dwell ${rules.long_dwell_points}, many trains ${rules.high_train_count_points}, high delay ${rules.high_delay_points},
      disruption ${rules.disruption_points}. Change a threshold and re-run the analysis.</p>
    <form id="rules-form" class="form-grid">${fields.map(([k, l, min, max]) => `
      <label>${l}<input type="number" name="${k}" value="${rules[k]}" min="${min}" ${max ? `max="${max}"` : ""} step="1" required></label>`).join("")}
      <div class="form-actions"><button type="button" class="btn btn-light" onclick="Modal.close()">Close</button>
      <button class="btn btn-primary" type="submit">Re-run analysis</button></div></form>`);
  body.querySelector("#rules-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const button = e.target.querySelector("[type=submit]");
    const values = Object.fromEntries([...new FormData(e.target)].map(([k, v]) => [k, Number(v)]));
    button.disabled = true; button.textContent = "Running…";
    try {
      const result = await api.post("/process", { force: false, rules: values });
      Modal.close();
      App.customRules = values;
      toast(`Analysis updated: ${result.congestion.windows_flagged} windows flagged for review.`);
      App.render();
    } catch (error) { toast(error.message, "bad"); button.disabled = false; button.textContent = "Re-run analysis"; }
  });
}
