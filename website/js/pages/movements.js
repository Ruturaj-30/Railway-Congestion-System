/* Train Movements: every train visit after the ETL matched schedule and events. */
PAGES.movements = {
  title: "Train Movements",
  filters: true,
  state: { search: "", status: "", page: 1 },
  async render(box, filters) {
    const data = await api.get("/trains", { ...filters, limit: 5000 });
    const all = data.trains;
    const count = (s) => all.filter(t => t.record_status === s).length;
    box.innerHTML = `
      ${pageHeader("Train Movements", "Timetable matched with recorded arrival and departure events, with delay and dwell for every visit.",
        `<a class="btn btn-light" href="${api.url("/reports/trains")}">Download CSV</a>`)}
      ${kpis([
        { label: "Train visits", value: fmt.num(all.length) },
        { label: "Fully matched", value: fmt.num(count("COMPLETE")), note: "Arrival and departure found", tone: "good" },
        { label: "Missing arrival", value: fmt.num(count("MISSING_ARRIVAL")), tone: "warn" },
        { label: "Missing departure", value: fmt.num(count("MISSING_DEPARTURE")), tone: "warn" },
        { label: "No events", value: fmt.num(count("NO_EVENTS")), tone: "bad" },
        { label: "Platform changes", value: fmt.num(all.filter(t => t.platform_changed).length), note: "Used a different platform" },
      ])}
      <section class="card"><div class="toolbar">
        <input type="search" id="m-search" placeholder="Search train number or name…" value="${esc(this.state.search)}">
        <div class="chips" id="m-chips">${[["", "All"], ["COMPLETE", "Matched"], ["MISSING_ARRIVAL", "Missing arrival"],
          ["MISSING_DEPARTURE", "Missing departure"], ["NO_EVENTS", "No events"]].map(([v, l]) =>
          `<button class="chip ${this.state.status === v ? "on" : ""}" data-v="${v}">${l}</button>`).join("")}</div>
      </div><div id="m-table"></div></section>`;

    const draw = () => {
      const q = this.state.search.toLowerCase();
      const rows = all.filter(t => (!this.state.status || t.record_status === this.state.status) &&
        (!q || `${t.train_id} ${t.train_name}`.toLowerCase().includes(q)));
      const per = 20, pages = Math.max(1, Math.ceil(rows.length / per));
      this.state.page = Math.min(this.state.page, pages);
      const shown = rows.slice((this.state.page - 1) * per, this.state.page * per);
      document.getElementById("m-table").innerHTML = table([
        { label: "Train", render: t => `<b>${esc(t.train_id)}</b><div class="sub">${esc(t.train_name)}</div>` },
        { label: "Type", render: t => `<span class="type-dot" style="background:${COLORS.types[t.train_type]}"></span>${esc(t.train_type)}` },
        { label: "Date", render: t => fmt.day(t.service_date) },
        { label: "Arrival (sched → actual)", render: t => `${fmt.time(t.scheduled_arrival)} → <b>${fmt.time(t.actual_arrival)}</b>` },
        { label: "Arr. delay", align: "num", render: t => delayCell(t.arrival_delay_min) },
        { label: "Departure (sched → actual)", render: t => `${fmt.time(t.scheduled_departure)} → <b>${fmt.time(t.actual_departure)}</b>` },
        { label: "Dep. delay", align: "num", render: t => delayCell(t.departure_delay_min) },
        { label: "Dwell", align: "num", render: t => fmt.min(t.dwell_time_min) },
        { label: "Platform", render: t => t.platform_changed
            ? `<span class="pf-change">${esc(t.scheduled_platform_id ?? "–")} → ${esc(t.actual_platform_id ?? "–")}</span>`
            : esc(t.actual_platform_id ?? t.scheduled_platform_id ?? "–") },
        { label: "Record", render: t => statusBadge(t.record_status) },
      ], shown) + `<div class="pager"><span>${fmt.num(rows.length)} visits</span>
        <button class="btn btn-light btn-sm" id="m-prev" ${this.state.page <= 1 ? "disabled" : ""}>Previous</button>
        <span>Page ${this.state.page} of ${pages}</span>
        <button class="btn btn-light btn-sm" id="m-next" ${this.state.page >= pages ? "disabled" : ""}>Next</button></div>`;
      document.getElementById("m-prev").onclick = () => { this.state.page--; draw(); };
      document.getElementById("m-next").onclick = () => { this.state.page++; draw(); };
    };
    document.getElementById("m-search").addEventListener("input", e => { this.state.search = e.target.value; this.state.page = 1; draw(); });
    document.querySelectorAll("#m-chips .chip").forEach(c => c.addEventListener("click", () => {
      this.state.status = c.dataset.v; this.state.page = 1;
      document.querySelectorAll("#m-chips .chip").forEach(x => x.classList.toggle("on", x === c)); draw();
    }));
    draw();
  },
};
