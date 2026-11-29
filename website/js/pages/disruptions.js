/* Disruptions: reported incidents and how much they delayed trains. */
PAGES.disruptions = {
  title: "Disruptions",
  filters: true,
  async render(box, filters) {
    const d = await api.get("/disruptions", filters);
    const i = d.impact || {};
    const affected = d.disruptions.reduce((s, x) => s + (x.trains_affected || 0), 0);
    box.innerHTML = `
      ${pageHeader("Disruptions", "Incident reports and their effect on punctuality. Trains arriving at an affected platform during an incident count as affected.")}
      ${kpis([
        { label: "Incident reports", value: fmt.num(d.disruptions.length) },
        { label: "Train visits affected", value: fmt.num(affected), tone: affected ? "warn" : "good" },
        { label: "Avg delay during incidents", value: fmt.min(i.avg_delay_during_disruption), tone: "bad" },
        { label: "Avg delay otherwise", value: fmt.min(i.avg_delay_normal), tone: "good" },
      ])}
      <div class="grid g-2">
        ${card("Incidents by type", chartBox("c-dtype"), { sub: "Reports and train visits affected" })}
        ${card("Delay impact", chartBox("c-dimpact"), { sub: "Average arrival delay, minutes" })}
      </div>
      ${card("Incident log", table([
        { key: "disruption_id", label: "Ref" },
        { label: "Type", render: x => `<b>${esc(x.disruption_type)}</b><div class="sub">${esc(x.description || "")}</div>` },
        { label: "Severity", render: x => statusBadge(x.severity) },
        { label: "Where", render: x => x.affects_all_platforms ? "All platforms" : `Platform ${esc(x.platform_id ?? "–")}` },
        { label: "Started", render: x => fmt.dateTime(x.start_time) },
        { label: "Ended", render: x => x.end_time ? fmt.time(x.end_time) : `<span class="muted">Not recorded</span>` },
        { key: "trains_affected", label: "Trains affected", align: "num" },
        { label: "Their avg delay", align: "num", render: x => delayCell(x.avg_delay_of_affected) },
      ], d.disruptions))}`;
    Charts.bar("c-dtype", d.by_type.map(x => x.disruption_type), [
      { label: "Reports", data: d.by_type.map(x => x.count), color: COLORS.blue },
      { label: "Train visits affected", data: d.by_type.map(x => x.trains_affected), color: COLORS.orange },
    ]);
    Charts.make("c-dimpact", { type: "bar",
      data: { labels: ["During an incident", "Normal operation"], datasets: [{ label: "Average arrival delay",
        data: [i.avg_delay_during_disruption, i.avg_delay_normal], backgroundColor: [COLORS.red, COLORS.green], borderRadius: 4, maxBarThickness: 70 }] },
      options: baseOptions({ yTitle: "minutes" }) });
  },
};
