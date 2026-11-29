/* Platform Usage: how busy each platform is, and where trains overlapped. */
PAGES.platforms = {
  title: "Platform Usage",
  filters: true,
  async render(box, filters) {
    const d = await api.get("/platforms", filters);
    const p = d.platforms;
    if (!p.length) { box.innerHTML = pageHeader("Platform Usage", "") + `<div class="empty">No platform data for these filters.</div>`; return; }
    const maxUse = Math.max(...p.map(x => x.utilization_percent), 1);
    box.innerHTML = `
      ${pageHeader("Platform Usage", "Occupancy, dwell and conflicts for each platform. A conflict is two trains on one platform at the same time.")}
      <div class="platform-grid">${p.map(x => `
        <div class="platform-card">
          <div class="pf-top"><span class="pf-num">${x.platform_id}</span><div><b>Platform ${x.platform_id}</b>
            <span>${fmt.num(x.train_count)} train visits</span></div>
            ${x.conflicts ? badge(`${x.conflicts} conflicts`, x.conflicts >= 10 ? "red" : "amber") : badge("No conflicts", "green")}</div>
          <div class="meter"><div style="width:${(x.utilization_percent / maxUse) * 100}%"></div></div>
          <div class="pf-stats">
            <div><span>Occupied</span><b>${fmt.pct(x.utilization_percent)}</b></div>
            <div><span>Avg dwell</span><b>${fmt.min(x.avg_dwell)}</b></div>
            <div><span>Avg delay</span><b>${fmt.min(x.avg_delay)}</b></div>
            <div><span>Passengers</span><b>${fmt.num(x.passengers)}</b></div>
          </div></div>`).join("")}</div>
      <div class="grid g-2">
        ${card("Train visits per platform", chartBox("c-pcount"), { sub: "Using the platform the train actually used" })}
        ${card("Average dwell and delay", chartBox("c-pdwell"), { sub: "Minutes, per platform" })}
      </div>
      ${card("Platform conflicts", table([
        { label: "Platform", render: c => `Platform ${c.platform_id}` },
        { label: "Trains", render: c => `<b>${esc(c.first_train_id)}</b> and <b>${esc(c.second_train_id)}</b>` },
        { label: "Overlap from", render: c => fmt.dateTime(c.overlap_start) },
        { label: "Until", render: c => fmt.time(c.overlap_end) },
        { label: "Overlap", align: "num", render: c => fmt.min(c.overlap_min) },
      ], [...d.conflicts].sort((a, b) => b.overlap_min - a.overlap_min), { empty: "No platform conflicts in this selection." }),
        { sub: `${d.conflicts.length} times two trains shared a platform, longest first` })}`;
    const labels = p.map(x => `Platform ${x.platform_id}`);
    Charts.bar("c-pcount", labels, [{ label: "Train visits", data: p.map(x => x.train_count), color: COLORS.blue }]);
    Charts.bar("c-pdwell", labels, [
      { label: "Avg dwell", data: p.map(x => x.avg_dwell), color: COLORS.blue },
      { label: "Avg arrival delay", data: p.map(x => x.avg_delay), color: COLORS.orange },
    ], { yTitle: "minutes" });
  },
};
