/* Punctuality & Delays: how late trains arrive and depart, and where. */
PAGES.punctuality = {
  title: "Punctuality & Delays",
  filters: true,
  async render(box, filters) {
    const d = await api.get("/delays", filters);
    const s = d.summary;
    if (!s || !s.trains_with_delay_data) { box.innerHTML = pageHeader("Punctuality & Delays", "") + `<div class="empty">No delay data for these filters.</div>`; return; }
    box.innerHTML = `
      ${pageHeader("Punctuality & Delays", "Arrival and departure delay against the timetable. A train is on time when it arrives within 5 minutes.")}
      ${kpis([
        { label: "On-time arrivals", value: fmt.pct(s.on_time_percent), tone: s.on_time_percent >= 80 ? "good" : "warn" },
        { label: "Average arrival delay", value: fmt.min(s.avg_arrival_delay_min) },
        { label: "Median arrival delay", value: fmt.min(s.median_arrival_delay_min) },
        { label: "Worst arrival delay", value: fmt.min(s.max_arrival_delay_min), tone: "bad" },
        { label: "Average departure delay", value: fmt.min(s.avg_departure_delay_min) },
      ])}
      <div class="grid g-2">
        ${card("How late trains arrive", chartBox("c-dist"), { sub: "Number of train visits in each delay band" })}
        ${card("Average delay by train type", chartBox("c-type"), { sub: "Minutes late, arrival and departure" })}
      </div>
      ${card("Delay day by day", chartBox("c-day", 260), { sub: "Average minutes late for each service day" })}
      ${card("Most delayed train visits", table([
        { label: "Train", render: t => `<b>${esc(t.train_id)}</b> ${esc(t.train_name)}` },
        { key: "train_type", label: "Type" },
        { label: "Date", render: t => fmt.day(t.service_date) },
        { label: "Platform", render: t => esc(t.actual_platform_id ?? "–") },
        { label: "Arrival delay", align: "num", render: t => delayCell(t.arrival_delay_min) },
        { label: "Departure delay", align: "num", render: t => delayCell(t.departure_delay_min) },
      ], d.most_delayed))}`;
    const bandColors = [COLORS.green, COLORS.blue, COLORS.amber, COLORS.orange, COLORS.red];
    Charts.make("c-dist", { type: "bar",
      data: { labels: d.distribution.map(x => x.delay_band), datasets: [{ label: "Train visits",
        data: d.distribution.map(x => x.train_count), backgroundColor: bandColors, borderRadius: 4, maxBarThickness: 48 }] },
      options: baseOptions({}) });
    Charts.bar("c-type", d.by_train_type.map(x => x.train_type), [
      { label: "Arrival delay", data: d.by_train_type.map(x => x.avg_arrival_delay), color: COLORS.blue },
      { label: "Departure delay", data: d.by_train_type.map(x => x.avg_departure_delay), color: COLORS.orange },
    ], { yTitle: "minutes" });
    Charts.line("c-day", d.by_day.map(x => fmt.day(x.service_date)), [
      { label: "Arrival delay", data: d.by_day.map(x => x.avg_arrival_delay), color: COLORS.blue },
      { label: "Departure delay", data: d.by_day.map(x => x.avg_departure_delay), color: COLORS.orange },
    ], { yTitle: "minutes" });
  },
};
