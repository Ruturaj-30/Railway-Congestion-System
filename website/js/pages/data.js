/* Data Management: upload the station files, run the cleaning pipeline, check data quality. */
const DATA_FILES = ["train_schedule.csv", "train_events.csv", "platform_assignments.csv", "passenger_counts.csv", "disruption_reports.csv"];

PAGES.data = {
  title: "Data Management",
  filters: false,
  async render(box) {
    const q = await api.get("/quality");
    const run = q.runs.find(r => r.run_id === q.latest_run_id);
    box.innerHTML = `
      ${pageHeader("Data Management", "Upload the station's operations files, run the cleaning pipeline and check what was fixed.")}
      ${kpis(run ? [
        { label: "Latest successful run", value: `#${run.run_id}`, note: fmt.dateTime(run.finished_at) },
        { label: "Rows read", value: fmt.num(run.rows_read) },
        { label: "Rows loaded", value: fmt.num(run.rows_loaded), tone: "good" },
        { label: "Issues found and handled", value: fmt.num(run.issues_found), tone: "warn" },
      ] : [{ label: "Latest run", value: "None yet", note: "Upload files and run the pipeline" }])}
      <div class="grid g-2">
        ${card("1. Upload station files", `
          <form id="up" class="stack">
            <p class="muted">CSV files, up to 5 MB each. Accepted names:</p>
            <ul class="file-list">${DATA_FILES.map(f => `<li class="mono">${f}</li>`).join("")}</ul>
            <input type="file" name="files" accept=".csv" multiple required>
            <button class="btn btn-primary" type="submit">Upload files</button>
            <div id="up-msg" class="hint"></div></form>`)}
        ${card("2. Clean and analyse", `
          <form id="pr" class="stack">
            <p class="muted">Standardises platform labels and timestamps, removes duplicates, matches events to the timetable,
              calculates delay and dwell, then scores congestion windows.</p>
            <label class="check"><input type="checkbox" name="force"> Reload even if these exact files were already processed</label>
            <button class="btn btn-primary" type="submit">Run pipeline</button>
            <div id="pr-msg" class="hint"></div></form>`)}
      </div>
      <div class="grid g-2">
        ${card("What the pipeline fixed", table([
          { key: "source_file", label: "File", render: r => `<span class="mono">${esc(r.source_file)}</span>` },
          { label: "Issue", render: r => fmt.label(r.issue_type) },
          { key: "action_taken", label: "Action taken" },
          { key: "count", label: "Rows", align: "num" },
        ], q.summary), { sub: "Latest successful run, grouped by issue",
          extra: `<a class="btn btn-light btn-sm" href="${api.url("/reports/quality")}">Download all issues</a>` })}
        ${card("Pipeline runs", table([
          { label: "Run", render: r => `#${r.run_id}` },
          { label: "Started", render: r => fmt.dateTime(r.started_at) },
          { label: "Status", render: r => statusBadge(r.status) },
          { label: "Rows loaded", align: "num", render: r => fmt.num(r.rows_loaded) },
          { label: "Issues", align: "num", render: r => fmt.num(r.issues_found) },
        ], q.runs.slice(0, 8)), { sub: "Most recent first" })}
      </div>
      ${card("Reports", `<div class="downloads">
          <a class="btn btn-light" href="${api.url("/reports/trains")}">Train movements (CSV)</a>
          <a class="btn btn-light" href="${api.url("/reports/congestion")}">Congestion windows (CSV)</a>
          <a class="btn btn-light" href="${api.url("/reports/quality")}">Data quality log (CSV)</a></div>`,
        { sub: "Processed data for sharing or offline review" })}`;

    document.getElementById("up").addEventListener("submit", async (e) => {
      e.preventDefault();
      const msg = document.getElementById("up-msg");
      const form = new FormData();
      [...e.target.files.files].forEach(f => form.append("files", f));
      msg.textContent = "Uploading and checking files…";
      try { const r = await api.upload("/upload", form); msg.textContent = `Saved: ${r.saved_files.join(", ")}. Now run the pipeline.`; toast("Files uploaded."); }
      catch (error) { msg.textContent = error.message; toast(error.message, "bad"); }
    });
    document.getElementById("pr").addEventListener("submit", async (e) => {
      e.preventDefault();
      const msg = document.getElementById("pr-msg"), button = e.target.querySelector("button");
      button.disabled = true; msg.textContent = "Running the pipeline, this can take a few seconds…";
      try {
        const r = await api.post("/process", { force: e.target.force.checked, rules: App.customRules || null });
        msg.textContent = `${r.etl.message} Congestion: ${r.congestion.windows_flagged} windows flagged.`;
        toast("Pipeline finished."); setTimeout(() => App.render(), 1500);
      } catch (error) { msg.textContent = error.message; toast(error.message, "bad"); }
      button.disabled = false;
    });
  },
};
