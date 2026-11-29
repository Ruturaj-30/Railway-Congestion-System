/*
 * app.js
 * ------
 * Starts the operator console: sign-in, the side menu, the filter bar,
 * and switching between pages (the part after # in the address, e.g. #/bookings).
 */
const MENU = [
  { section: "Operations" },
  { id: "overview", label: "Station Overview", icon: "M3 13h8V3H3v10zm0 8h8v-6H3v6zm10 0h8V11h-8v10zm0-18v6h8V3h-8z" },
  { id: "movements", label: "Train Movements", icon: "M12 2c-4 0-8 .5-8 4v9.5A3.5 3.5 0 0 0 7.5 19L6 20.5v.5h12v-.5L16.5 19a3.5 3.5 0 0 0 3.5-3.5V6c0-3.5-4-4-8-4zM7.5 17A1.5 1.5 0 1 1 9 15.5 1.5 1.5 0 0 1 7.5 17zm3.5-7H6V6h5v4zm2 0V6h5v4h-5zm3.5 7a1.5 1.5 0 1 1 1.5-1.5 1.5 1.5 0 0 1-1.5 1.5z" },
  { id: "punctuality", label: "Punctuality & Delays", icon: "M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2zm1 11h-5v-2h3V6h2z" },
  { id: "platforms", label: "Platform Usage", icon: "M4 18h16v2H4zm0-5h16v3H4zm2-9h12l2 7H4z" },
  { id: "congestion", label: "Congestion Review", icon: "M1 21h22L12 2 1 21zm12-3h-2v-2h2v2zm0-4h-2v-4h2v4z" },
  { id: "disruptions", label: "Disruptions", icon: "M13 2 3 14h7l-1 8 10-12h-7z" },
  { section: "Passengers" },
  { id: "bookings", label: "Bookings Management", icon: "M20 6H4a2 2 0 0 0-2 2v3a2 2 0 0 1 0 4v3a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-3a2 2 0 0 1 0-4V8a2 2 0 0 0-2-2zm-7 11h-2v-2h2zm0-4h-2v-2h2zm0-4h-2V7h2z" },
  { section: "Data" },
  { id: "data", label: "Data Management", icon: "M12 3C7 3 3 4.8 3 7v10c0 2.2 4 4 9 4s9-1.8 9-4V7c0-2.2-4-4-9-4zm0 2c4.4 0 7 1.5 7 2s-2.6 2-7 2-7-1.5-7-2 2.6-2 7-2zm7 12c0 .5-2.6 2-7 2s-7-1.5-7-2v-2.3A15 15 0 0 0 12 16a15 15 0 0 0 7-1.3z" },
];

const App = {
  filters: { start_date: "", end_date: "", platform_id: "", train_type: "", time_period: "" },

  start() {
    window.addEventListener("hashchange", () => this.render());
    window.addEventListener("signed-out", () => this.showSignIn("Your session has ended. Please sign in again."));
    if (Auth.key) this.showConsole(); else this.showSignIn();
  },

  /* ---------- sign-in ---------- */
  showSignIn(message = "") {
    document.getElementById("app").innerHTML = `
      <div class="signin">
        <div class="signin-art">
          <div class="brand brand-lg">${logo()}<div><strong>Vande Bharat</strong><span>DEVL Central station</span></div></div>
          <h1>Station Operations Console</h1>
          <p>Punctuality, platform usage, congestion review and passenger bookings for DEVL Central, in one place.</p>
          <ul><li>Reconciled train movements</li><li>Dwell and delay analysis</li><li>Congestion windows flagged for review</li><li>Passenger bookings management</li></ul>
          <img class="signin-train" src="img/train.svg" alt="">
        </div>
        <form class="signin-form" id="signin">
          <h2>Operator sign in</h2>
          <p class="muted">Enter the operator access key issued to station staff.</p>
          ${message ? `<div class="alert">${esc(message)}</div>` : ""}
          <label>Access key<input type="password" id="key" autocomplete="current-password" required></label>
          <button class="btn btn-primary btn-block" type="submit">Sign in</button>
          <p class="hint" id="signin-msg"></p>
        </form>
      </div>`;
    document.getElementById("signin").addEventListener("submit", async (e) => {
      e.preventDefault();
      const msg = document.getElementById("signin-msg");
      const button = e.target.querySelector("button");
      button.disabled = true; msg.textContent = "Checking key…";
      Auth.save(document.getElementById("key").value.trim());
      try {
        await api.get("/bookings", { search: "__check__" });
        this.showConsole();
      } catch (error) {
        Auth.clear();
        msg.textContent = error.status === 401 ? "That access key is not correct." : error.message;
        button.disabled = false;
      }
    });
  },

  signOut() { Auth.clear(); this.showSignIn("You have signed out."); },

  /* ---------- the console layout ---------- */
  showConsole() {
    document.getElementById("app").innerHTML = `
      <div class="shell">
        <aside class="sidebar" id="sidebar">
          <div class="brand">${logo()}<div><strong>Vande Bharat</strong><span>DEVL Central</span></div></div>
          <nav>${MENU.map(m => m.section ? `<div class="nav-section">${m.section}</div>` :
            `<a href="#/${m.id}" data-page="${m.id}"><svg viewBox="0 0 24 24"><path d="${m.icon}"/></svg>${m.label}</a>`).join("")}</nav>
          <div class="sidebar-foot"><span class="dot" id="server-dot"></span><span id="server-text">Checking server…</span></div>
        </aside>
        <div class="main">
          <header class="topbar">
            <button class="icon-btn menu-btn" id="menu-btn" aria-label="Menu">☰</button>
            <div class="topbar-title" id="topbar-title"></div>
            <div class="topbar-right"><span class="user-chip">Station operator</span>
              <button class="btn btn-light btn-sm" id="signout">Sign out</button></div>
          </header>
          <div class="filters" id="filters"></div>
          <main id="page"></main>
          <footer class="foot">Vande Bharat · DEVL Central station operations · Data source: station operations files processed by the ETL pipeline</footer>
        </div>
      </div>`;
    document.getElementById("signout").addEventListener("click", () => this.signOut());
    document.getElementById("menu-btn").addEventListener("click", () =>
      document.getElementById("sidebar").classList.toggle("open"));
    this.checkServer();
    this.render();
  },

  async checkServer() {
    const dot = document.getElementById("server-dot"), text = document.getElementById("server-text");
    try { await api.get("/health"); dot.className = "dot dot-ok"; text.textContent = "Server online"; }
    catch (e) { dot.className = "dot dot-bad"; text.textContent = "Server offline"; }
  },

  /* ---------- filter bar (for analytics pages) ---------- */
  renderFilters(show) {
    const box = document.getElementById("filters");
    if (!show) { box.innerHTML = ""; box.hidden = true; return; }
    box.hidden = false;
    const f = this.filters;
    const opt = (list, value) => list.map(([v, l]) => `<option value="${v}" ${String(value) === String(v) ? "selected" : ""}>${l}</option>`).join("");
    box.innerHTML = `
      <label>From<input type="date" id="f-start" value="${f.start_date}" min="2026-11-02" max="2026-11-08"></label>
      <label>To<input type="date" id="f-end" value="${f.end_date}" min="2026-11-02" max="2026-11-08"></label>
      <label>Platform<select id="f-platform">${opt([["", "All platforms"], ...[1, 2, 3, 4, 5, 6].map(p => [p, "Platform " + p])], f.platform_id)}</select></label>
      <label>Train type<select id="f-type">${opt([["", "All types"], ["Express", "Express"], ["Passenger", "Passenger"], ["Suburban", "Suburban"], ["Freight", "Freight"]], f.train_type)}</select></label>
      <label>Time of day<select id="f-period">${opt([["", "All day"], ["Morning", "Morning (5–12)"], ["Afternoon", "Afternoon (12–17)"], ["Evening", "Evening (17–21)"], ["Night", "Night (21–5)"]], f.time_period)}</select></label>
      <button class="btn btn-primary btn-sm" id="f-apply">Apply</button>
      <button class="btn btn-light btn-sm" id="f-reset">Reset</button>`;
    document.getElementById("f-apply").addEventListener("click", () => {
      this.filters = {
        start_date: document.getElementById("f-start").value, end_date: document.getElementById("f-end").value,
        platform_id: document.getElementById("f-platform").value, train_type: document.getElementById("f-type").value,
        time_period: document.getElementById("f-period").value,
      };
      this.render();
    });
    document.getElementById("f-reset").addEventListener("click", () => {
      Object.keys(this.filters).forEach(k => { this.filters[k] = ""; });
      this.render();
    });
  },

  /* ---------- show the page named in the address ---------- */
  async render() {
    if (!document.getElementById("page")) return;
    const id = (location.hash.replace("#/", "") || "overview").split("?")[0];
    const page = PAGES[id] || PAGES.overview;
    document.querySelectorAll(".sidebar a").forEach(a => a.classList.toggle("active", a.dataset.page === (PAGES[id] ? id : "overview")));
    document.getElementById("sidebar").classList.remove("open");
    document.getElementById("topbar-title").textContent = page.title;
    document.title = `${page.title} · Vande Bharat`;
    this.renderFilters(page.filters);
    Charts.destroyAll();
    Modal.close();
    const box = document.getElementById("page");
    box.innerHTML = loading();
    try { await page.render(box, { ...this.filters }); }
    catch (error) { box.innerHTML = errorBox(error.message); }
  },
};

function logo() {
  return `<svg class="logo" viewBox="0 0 40 40" aria-hidden="true"><rect width="40" height="40" rx="10" fill="#f47230"/>
    <path d="M12 9h16a4 4 0 0 1 4 4v11a4 4 0 0 1-4 4l3 4h-3l-3-4h-10l-3 4H9l3-4a4 4 0 0 1-4-4V13a4 4 0 0 1 4-4zm0 4v6h16v-6zm2 10a1.6 1.6 0 1 0 0 .1zm12 0a1.6 1.6 0 1 0 0 .1z" fill="#fff"/></svg>`;
}

App.start();
