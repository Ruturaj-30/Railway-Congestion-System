/*
 * ui.js
 * -----
 * Small helpers shared by every page: formatting, KPI tiles, tables,
 * charts (Chart.js), pop-up windows (modals) and notifications.
 */
/* Every page file adds itself to PAGES, e.g. PAGES.overview = { title, render } */
const PAGES = {};

const COLORS = {
  blue: "#257de0", orange: "#f47230", green: "#00a37a", amber: "#e09a00", red: "#d64545",
  navy: "#0e3d7e", grid: "#e8ecf2", text: "#5b6577",
  types: { Express: "#257de0", Passenger: "#f47230", Suburban: "#00a37a", Freight: "#b8860b" },
};

/* ---------- formatting ---------- */
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = {
  num: (v, d = 0) => (v === null || v === undefined || Number.isNaN(v)) ? "–" : Number(v).toLocaleString("en-IN", { maximumFractionDigits: d, minimumFractionDigits: d }),
  min: (v) => (v === null || v === undefined) ? "–" : `${Number(v).toFixed(1)} min`,
  pct: (v) => (v === null || v === undefined) ? "–" : `${Number(v).toFixed(1)}%`,
  money: (v) => `₹ ${Number(v || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`,
  time: (v) => v ? new Date(v).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }) : "–",
  date: (v) => v ? new Date(v).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) : "–",
  day: (v) => v ? new Date(v).toLocaleDateString("en-GB", { weekday: "short", day: "2-digit", month: "short" }) : "–",
  dateTime: (v) => v ? `${fmt.day(v)}, ${fmt.time(v)}` : "–",
  hour: (h) => `${String(h).padStart(2, "0")}:00`,
  label: (s) => String(s || "").replace(/_/g, " ").toLowerCase().replace(/^\w/, c => c.toUpperCase()),
};

/* ---------- building blocks (return HTML strings) ---------- */
function pageHeader(title, subtitle, actions = "") {
  return `<div class="page-head"><div><h1>${esc(title)}</h1><p>${esc(subtitle)}</p></div>
          <div class="page-actions">${actions}</div></div>`;
}

function kpis(items) {
  return `<div class="kpis">${items.map(k => `
    <div class="kpi ${k.tone ? "kpi-" + k.tone : ""}">
      <div class="kpi-label">${esc(k.label)}</div>
      <div class="kpi-value">${k.value}</div>
      ${k.note ? `<div class="kpi-note">${esc(k.note)}</div>` : ""}
    </div>`).join("")}</div>`;
}

function card(title, body, { sub = "", extra = "", cls = "" } = {}) {
  return `<section class="card ${cls}">
    <div class="card-head"><div><h2>${esc(title)}</h2>${sub ? `<p>${esc(sub)}</p>` : ""}</div>${extra}</div>
    <div class="card-body">${body}</div></section>`;
}

function chartBox(id, height = 280) {
  return `<div class="chart-box" style="height:${height}px"><canvas id="${id}"></canvas></div>`;
}

/** columns: [{key, label, render?(row), align?}] */
function table(columns, rows, { empty = "No records for this selection." } = {}) {
  if (!rows.length) return `<div class="empty">${esc(empty)}</div>`;
  return `<div class="table-wrap"><table class="data">
    <thead><tr>${columns.map(c => `<th class="${c.align || ""}">${esc(c.label)}</th>`).join("")}</tr></thead>
    <tbody>${rows.map(r => `<tr>${columns.map(c =>
      `<td class="${c.align || ""}">${c.render ? c.render(r) : esc(r[c.key] ?? "–")}</td>`).join("")}</tr>`).join("")}
    </tbody></table></div>`;
}

function badge(text, tone = "grey") { return `<span class="badge badge-${tone}">${esc(text)}</span>`; }

const STATUS_TONE = {
  COMPLETE: "green", MISSING_ARRIVAL: "amber", MISSING_DEPARTURE: "amber", NO_EVENTS: "red",
  CONFIRMED: "green", CANCELLED: "red", SUCCESS: "green", FAILED: "red", RUNNING: "blue", REPLACED: "grey",
  High: "red", Medium: "amber", Low: "blue",
};
const statusBadge = (s) => badge(fmt.label(s), STATUS_TONE[s] || "grey");

function delayCell(v) {
  if (v === null || v === undefined) return `<span class="muted">–</span>`;
  const tone = v <= 5 ? "ok" : v <= 15 ? "warn" : "bad";
  return `<span class="delay delay-${tone}">${v > 0 ? "+" : ""}${Number(v).toFixed(0)} min</span>`;
}

function loading(text = "Loading station data…") {
  return `<div class="loading"><div class="spinner"></div><span>${esc(text)}</span></div>`;
}

function errorBox(message) {
  return `<div class="error-box"><strong>Something went wrong.</strong> ${esc(message)}
          <button class="btn btn-light" onclick="App.render()">Try again</button></div>`;
}

/* ---------- charts ---------- */
const Charts = {
  list: [],
  destroyAll() { this.list.forEach(c => c.destroy()); this.list = []; },
  make(id, config) {
    const el = document.getElementById(id);
    if (!el || typeof Chart === "undefined") return null;
    const chart = new Chart(el, config);
    this.list.push(chart);
    return chart;
  },
  /** bar chart: series = [{label, data, color}] */
  bar(id, labels, series, { horizontal = false, stacked = false, yTitle = "" } = {}) {
    return this.make(id, {
      type: "bar",
      data: { labels, datasets: series.map(s => ({
        label: s.label, data: s.data, backgroundColor: s.color, borderRadius: 4,
        borderSkipped: "start", maxBarThickness: 34, borderColor: "#fff", borderWidth: stacked ? 1 : 0 })) },
      options: baseOptions({ horizontal, stacked, legend: series.length > 1, yTitle }),
    });
  },
  line(id, labels, series, { yTitle = "" } = {}) {
    return this.make(id, {
      type: "line",
      data: { labels, datasets: series.map(s => ({
        label: s.label, data: s.data, borderColor: s.color, backgroundColor: s.color,
        borderWidth: 2, pointRadius: 3, pointHoverRadius: 5, tension: 0.3, fill: false })) },
      options: baseOptions({ legend: series.length > 1, yTitle }),
    });
  },
  doughnut(id, labels, data, colors) {
    return this.make(id, {
      type: "doughnut",
      data: { labels, datasets: [{ data, backgroundColor: colors, borderColor: "#fff", borderWidth: 2 }] },
      options: { maintainAspectRatio: false, cutout: "62%",
        plugins: { legend: { position: "right", labels: { usePointStyle: true, boxWidth: 8, boxHeight: 8, color: COLORS.text } } } },
    });
  },
};

function baseOptions({ horizontal = false, stacked = false, legend = false, yTitle = "" }) {
  const valueAxis = { beginAtZero: true, stacked, grid: { color: COLORS.grid }, border: { display: false },
    ticks: { color: COLORS.text }, title: { display: !!yTitle, text: yTitle, color: COLORS.text } };
  const catAxis = { stacked, grid: { display: false }, ticks: { color: COLORS.text } };
  return {
    maintainAspectRatio: false, indexAxis: horizontal ? "y" : "x",
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: { display: legend, position: "top", align: "end", labels: { usePointStyle: true, boxWidth: 8, boxHeight: 8, color: COLORS.text } },
      tooltip: { backgroundColor: "#0b1f3f", padding: 10, cornerRadius: 8 },
    },
    scales: horizontal ? { x: valueAxis, y: catAxis } : { x: catAxis, y: valueAxis },
  };
}

/* ---------- modal & toast ---------- */
const Modal = {
  open(title, bodyHtml, { wide = false } = {}) {
    const root = document.getElementById("modal-root");
    root.innerHTML = `<div class="modal-backdrop" data-close="1">
      <div class="modal ${wide ? "modal-wide" : ""}" role="dialog" aria-modal="true" aria-label="${esc(title)}">
        <div class="modal-head"><h3>${esc(title)}</h3><button class="icon-btn" data-close="1" aria-label="Close">✕</button></div>
        <div class="modal-body">${bodyHtml}</div></div></div>`;
    root.querySelectorAll("[data-close]").forEach(el => el.addEventListener("click", e => {
      if (e.target === el) Modal.close();
    }));
    return root.querySelector(".modal-body");
  },
  close() { document.getElementById("modal-root").innerHTML = ""; },
};

function toast(message, tone = "ok") {
  const box = document.createElement("div");
  box.className = `toast toast-${tone}`;
  box.textContent = message;
  document.getElementById("toast-root").appendChild(box);
  setTimeout(() => box.classList.add("show"), 10);
  setTimeout(() => { box.classList.remove("show"); setTimeout(() => box.remove(), 300); }, 4200);
}
