/* Station Overview: the key numbers for the station, and what needs attention. */
PAGES.overview = {
  title: "Station Overview",
  filters: true,
  async render(box, filters) {
    const [data, flagged, trains] = await Promise.all([
      api.get("/analytics", filters),
      api.get("/congestion", { ...filters, flagged_only: true }),
      api.get("/trains", { ...filters, limit: 5000 }),
    ]);
    const k = data.kpis;
    if (!k || !k.total_train_visits) { box.innerHTML = pageHeader("Station Overview", "DEVL Central") + `<div class="empty">No train visits match these filters.</div>`; return; }

    const topWindows = [...flagged.windows].sort((a, b) => b.congestion_score - a.congestion_score).slice(0, 6);
    const latest = trains.trains.filter(t => t.actual_arrival)
      .sort((a, b) => b.actual_arrival.localeCompare(a.actual_arrival)).slice(0, 8);

    box.innerHTML = `
      <section class="hero">
        <div class="hero-text"><span class="hero-tag">DEVL Central · Operations</span>
          <h1>Station Overview</h1>
          <p>How the station is running: traffic, punctuality and congestion at a glance.</p>
          <a class="btn btn-primary" href="#/congestion">Review congestion (${k.congestion_alerts})</a></div>
        <img class="hero-train" src="img/train.svg" alt="Passenger train at DEVL Central">
      </section>
      ${kpis([
        { label: "Train visits", value: fmt.num(k.total_train_visits), note: `${k.unique_trains} different trains` },
        { label: "On-time arrivals", value: fmt.pct(k.on_time_percent), note: "Within 5 minutes", tone: k.on_time_percent >= 80 ? "good" : "warn" },
        { label: "Average arrival delay", value: fmt.min(k.avg_arrival_delay_min), note: `Departure ${fmt.min(k.avg_departure_delay_min)}` },
        { label: "Average dwell time", value: fmt.min(k.avg_dwell_time_min), note: "Time stopped at platform" },
        { label: "Passengers", value: fmt.num(k.total_passengers), note: "Boarding + alighting" },
        { label: "Congestion alerts", value: fmt.num(k.congestion_alerts), note: `${k.platform_changes} platform changes`, tone: k.congestion_alerts ? "bad" : "good" },
      ])}
      <div class="grid g-2">
        ${card("Trains per hour", chartBox("c-hourly"), { sub: "Train visits by scheduled hour of arrival" })}
        ${card("Scheduled vs actual arrivals", chartBox("c-compare"), { sub: "Arrivals per hour: timetable compared with what happened" })}
      </div>
      <div class="grid g-3-2">
        ${card("Latest train movements", board(latest), { sub: "Most recent recorded arrivals", cls: "card-dark",
          extra: `<a class="link light" href="#/movements">All movements →</a>` })}
        ${card("Needs review", reviewList(topWindows), { sub: "Highest scoring congestion windows",
          extra: `<a class="link" href="#/congestion">Open review →</a>` })}
      </div>
      ${card("Performance by time of day", table([
        { key: "time_period", label: "Period" },
        { key: "train_count", label: "Trains", align: "num" },
        { label: "Passengers", align: "num", render: r => fmt.num(r.passengers) },
        { label: "Avg arrival delay", align: "num", render: r => delayCell(r.avg_delay) },
        { label: "Avg dwell", align: "num", render: r => fmt.min(r.avg_dwell) },
      ], sortPeriods(data.by_time_period)))}`;

    Charts.bar("c-hourly", data.hourly_traffic.map(h => fmt.hour(h.hour_of_day)),
      [{ label: "Train visits", data: data.hourly_traffic.map(h => h.train_count), color: COLORS.blue }]);
    Charts.line("c-compare", data.scheduled_vs_actual.map(h => fmt.hour(h.hour)), [
      { label: "Scheduled", data: data.scheduled_vs_actual.map(h => h.scheduled_arrivals), color: COLORS.blue },
      { label: "Actual", data: data.scheduled_vs_actual.map(h => h.actual_arrivals), color: COLORS.orange },
    ]);
  },
};

function sortPeriods(rows) {
  const order = ["Morning", "Afternoon", "Evening", "Night"];
  return [...rows].sort((a, b) => order.indexOf(a.time_period) - order.indexOf(b.time_period));
}

function board(rows) {
  if (!rows.length) return `<div class="empty">No movements recorded.</div>`;
  return `<div class="board"><div class="board-row board-head"><span>Time</span><span>Train</span><span>Type</span><span>Pf</span><span>Status</span></div>
    ${rows.map(t => {
      const d = t.arrival_delay_min;
      const status = d === null ? "Arrived" : d <= 5 ? "On time" : `Late ${Math.round(d)} min`;
      return `<div class="board-row"><span class="mono">${fmt.time(t.actual_arrival)}</span>
        <span><b>${esc(t.train_id)}</b> ${esc(t.train_name)}</span><span>${esc(t.train_type)}</span>
        <span class="mono">${esc(t.actual_platform_id ?? "–")}</span>
        <span class="${d !== null && d > 5 ? "late" : "ontime"}">${status}</span></div>`;
    }).join("")}</div>`;
}

function reviewList(windows) {
  if (!windows.length) return `<div class="empty">No congestion windows flagged.</div>`;
  return `<ul class="review">${windows.map(w => `
    <li><div class="score score-${w.congestion_score >= 60 ? "high" : "mid"}">${Math.round(w.congestion_score)}</div>
      <div><b>Platform ${w.platform_id} · ${fmt.day(w.window_start)}, ${fmt.time(w.window_start)}–${fmt.time(w.window_end)}</b>
      <span>${esc(w.reasons)}</span></div></li>`).join("")}</ul>`;
}
