/* Bookings Management: all passenger bookings. Staff can search, add, change, cancel and send tickets. */
PAGES.bookings = {
  title: "Bookings Management",
  filters: false,
  state: { search: "", status: "", service_date: "" },
  page: 1,
  rows: [],
  async render(box) {
    box.innerHTML = `
      <section class="hero hero-slim">
        <div class="hero-text"><span class="hero-tag">Passengers</span>
          <h1>Bookings Management</h1>
          <p>All passenger bookings for DEVL Central departures. Search, change, cancel or resend e-tickets.</p>
          <button class="btn btn-primary" id="b-new">+ New booking</button></div>
        <img class="hero-train" src="img/train.svg" alt="">
      </section>
      <div id="b-kpis">${loading("Loading bookings…")}</div>
      <section class="card"><div class="toolbar">
        <input type="search" id="b-search" placeholder="Search reference, passenger, email or train…" value="${esc(this.state.search)}">
        <select id="b-date"><option value="">All travel dates</option>${SERVICE_DATES.map(d =>
          `<option value="${d}" ${this.state.service_date === d ? "selected" : ""}>${fmt.day(d)}</option>`).join("")}</select>
        <select id="b-status"><option value="">All statuses</option>
          <option value="CONFIRMED" ${this.state.status === "CONFIRMED" ? "selected" : ""}>Confirmed</option>
          <option value="CANCELLED" ${this.state.status === "CANCELLED" ? "selected" : ""}>Cancelled</option></select>
      </div><div id="b-table"></div></section>`;

    document.getElementById("b-new").addEventListener("click", () => newBookingModal());
    let timer;
    document.getElementById("b-search").addEventListener("input", e => {
      clearTimeout(timer); timer = setTimeout(() => { this.state.search = e.target.value.trim(); this.load(); }, 300);
    });
    document.getElementById("b-date").addEventListener("change", e => { this.state.service_date = e.target.value; this.load(); });
    document.getElementById("b-status").addEventListener("change", e => { this.state.status = e.target.value; this.load(); });
    await this.load();
  },

  async load() {
    const data = await api.get("/bookings", this.state);
    const s = data.summary;
    document.getElementById("b-kpis").innerHTML = kpis([
      { label: "Bookings", value: fmt.num(s.total_bookings) },
      { label: "Confirmed", value: fmt.num(s.confirmed), tone: "good" },
      { label: "Cancelled", value: fmt.num(s.cancelled), tone: s.cancelled ? "bad" : "" },
      { label: "Seats booked", value: fmt.num(s.seats_booked) },
      { label: "Fare revenue", value: fmt.money(s.revenue), note: "Confirmed bookings" },
    ]);
    this.rows = data.bookings;
    this.page = 1;
    this.draw();
  },

  /** Show one page (20 bookings) of the table. */
  draw() {
    const per = 20, pages = Math.max(1, Math.ceil(this.rows.length / per));
    this.page = Math.min(Math.max(this.page, 1), pages);
    const shown = this.rows.slice((this.page - 1) * per, this.page * per);
    const box = document.getElementById("b-table");
    box.innerHTML = table([
      { label: "Reference", render: b => `<b class="mono">${esc(b.booking_ref)}</b><div class="sub">${fmt.date(b.created_at)}</div>` },
      { label: "Passenger", render: b => `<b>${esc(b.passenger_name)}</b><div class="sub">${esc(b.passenger_email)}</div>` },
      { label: "Train", render: b => `<b>${esc(b.train_id)}</b> ${esc(b.train_name)}<div class="sub">${esc(b.train_type)}</div>` },
      { label: "Departure", render: b => `<b>${fmt.time(b.departure_time)}</b><div class="sub">${fmt.day(b.service_date)} · Pf ${esc(b.platform_id ?? "TBA")}</div>` },
      { label: "Seats", render: b => `${esc(b.seats)} × ${esc(b.travel_class)}` },
      { label: "Fare", align: "num", render: b => fmt.money(b.fare) },
      { label: "Status", render: b => statusBadge(b.status) + (b.email_sent ? `<div class="sub">Ticket emailed</div>` : "") },
      { label: "", render: b => `<div class="row-actions">
          <button class="btn btn-light btn-xs" data-act="ticket" data-ref="${esc(b.booking_ref)}">Ticket</button>
          ${b.status === "CONFIRMED" ? `
          <button class="btn btn-light btn-xs" data-act="edit" data-ref="${esc(b.booking_ref)}">Edit</button>
          <button class="btn btn-light btn-xs" data-act="email" data-ref="${esc(b.booking_ref)}">Email</button>
          <button class="btn btn-danger btn-xs" data-act="cancel" data-ref="${esc(b.booking_ref)}">Cancel</button>` : ""}</div>` },
    ], shown, { empty: "No bookings match this search." }) + `<div class="pager"><span>${fmt.num(this.rows.length)} bookings</span>
      <button class="btn btn-light btn-sm" id="b-prev" ${this.page <= 1 ? "disabled" : ""}>Previous</button>
      <span>Page ${this.page} of ${pages}</span>
      <button class="btn btn-light btn-sm" id="b-next" ${this.page >= pages ? "disabled" : ""}>Next</button></div>`;
    document.getElementById("b-prev").onclick = () => { this.page--; this.draw(); };
    document.getElementById("b-next").onclick = () => { this.page++; this.draw(); };
    const byRef = Object.fromEntries(shown.map(b => [b.booking_ref, b]));
    box.querySelectorAll("[data-act]").forEach(btn => btn.addEventListener("click", () => {
      const booking = byRef[btn.dataset.ref];
      ({ ticket: showTicket, edit: editModal, email: emailTicket, cancel: cancelModal })[btn.dataset.act](booking, btn);
    }));
  },
};

const SERVICE_DATES = ["2026-11-02", "2026-11-03", "2026-11-04", "2026-11-05", "2026-11-06", "2026-11-07", "2026-11-08"];
const FARES = { Express: 450, Passenger: 150, Suburban: 30 };
const FIRST_CLASS = 2.5;
const fareFor = (type, cls, seats) => (FARES[type] || 0) * (cls === "First Class" ? FIRST_CLASS : 1) * seats;

function passengerFields(b = {}) {
  return `
    <label>Passenger name<input name="passenger_name" required minlength="2" maxlength="100" value="${esc(b.passenger_name || "")}"></label>
    <label>Email (e-ticket is sent here)<input name="passenger_email" type="email" required maxlength="150" value="${esc(b.passenger_email || "")}"></label>
    <label>Phone (optional)<input name="passenger_phone" pattern="[0-9+\\- ]{7,20}" value="${esc(b.passenger_phone || "")}"></label>
    <label>Seats<input name="seats" type="number" min="1" max="10" required value="${esc(b.seats || 1)}"></label>
    <label>Class<select name="travel_class">${["Second Class", "First Class"].map(c =>
      `<option ${b.travel_class === c ? "selected" : ""}>${c}</option>`).join("")}</select></label>`;
}

function formData(form) {
  const data = Object.fromEntries(new FormData(form));
  data.seats = Number(data.seats);
  if (!data.passenger_phone) data.passenger_phone = null;
  return data;
}

async function newBookingModal() {
  const body = Modal.open("New passenger booking", `
    <form id="nb" class="form-grid">
      <label>Travel date<select name="date" required>${SERVICE_DATES.map(d => `<option value="${d}">${fmt.day(d)}</option>`).join("")}</select></label>
      <label class="span-2">Train<select name="schedule_id" required><option value="">Loading trains…</option></select></label>
      ${passengerFields()}
      <div class="fare-box span-2" id="nb-fare">Choose a train to see the fare.</div>
      <div class="form-actions"><button type="button" class="btn btn-light" onclick="Modal.close()">Close</button>
        <button class="btn btn-primary" type="submit">Confirm booking</button></div>
    </form>`, { wide: true });
  const form = body.querySelector("#nb");
  let trains = [];
  const updateFare = () => {
    const t = trains.find(x => x.schedule_id === form.schedule_id.value);
    const box = body.querySelector("#nb-fare");
    if (!t) { box.textContent = "Choose a train to see the fare."; return; }
    const seats = Number(form.seats.value) || 0;
    box.innerHTML = `<span>${seats} × ${esc(form.travel_class.value)} on ${esc(t.train_id)} ${esc(t.train_name)} · ${t.seats_left} seats left</span>
      <b>${fmt.money(fareFor(t.train_type, form.travel_class.value, seats))}</b>`;
  };
  const loadTrains = async () => {
    form.schedule_id.innerHTML = `<option value="">Loading trains…</option>`;
    try {
      trains = (await api.get("/bookings/trains", { service_date: form.date.value })).trains;
      form.schedule_id.innerHTML = `<option value="">Select a departure</option>` + trains.map(t =>
        `<option value="${esc(t.schedule_id)}" ${t.seats_left <= 0 ? "disabled" : ""}>${fmt.time(t.scheduled_departure)} · ${esc(t.train_id)} ${esc(t.train_name)} (${esc(t.train_type)}) · Pf ${esc(t.platform_id ?? "TBA")} · ${t.seats_left > 0 ? t.seats_left + " seats left" : "Full"}</option>`).join("");
    } catch (error) { toast(error.message, "bad"); }
    updateFare();
  };
  form.date.addEventListener("change", loadTrains);
  ["schedule_id", "seats", "travel_class"].forEach(n => form[n].addEventListener("input", updateFare));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = formData(form); delete data.date;
    const button = form.querySelector("[type=submit]");
    button.disabled = true; button.textContent = "Booking…";
    try {
      const result = await api.post("/bookings", data);
      const b = result.booking;
      const done = Modal.open("Booking confirmed", `
        <div class="confirm"><div class="confirm-ref">${esc(b.booking_ref)}</div>
        <p><b>${esc(b.passenger_name)}</b> · ${esc(b.seats)} × ${esc(b.travel_class)} on ${esc(b.train_id)} ${esc(b.train_name)}</p>
        <p>${fmt.day(b.service_date)}, departs ${fmt.time(b.departure_time)} · ${fmt.money(b.fare)}</p>
        <p class="muted">${esc(result.email_message)}</p></div>
        <div class="form-actions"><button class="btn btn-light" onclick="Modal.close()">Done</button>
        <button class="btn btn-primary" id="done-ticket">View e-ticket</button></div>`);
      done.querySelector("#done-ticket").addEventListener("click", () => showTicket(b));
      PAGES.bookings.load();
    } catch (error) { toast(error.message, "bad"); button.disabled = false; button.textContent = "Confirm booking"; }
  });
  loadTrains();
}

function editModal(b) {
  const body = Modal.open(`Change booking ${b.booking_ref}`, `
    <p class="muted">${esc(b.train_id)} ${esc(b.train_name)} · ${fmt.day(b.service_date)}, departs ${fmt.time(b.departure_time)}</p>
    <form id="eb" class="form-grid">${passengerFields(b)}
      <div class="fare-box span-2" id="eb-fare"></div>
      <div class="form-actions"><button type="button" class="btn btn-light" onclick="Modal.close()">Close</button>
      <button class="btn btn-primary" type="submit">Save changes</button></div></form>`, { wide: true });
  const form = body.querySelector("#eb");
  const updateFare = () => {
    body.querySelector("#eb-fare").innerHTML = `<span>New fare</span><b>${fmt.money(fareFor(b.train_type, form.travel_class.value, Number(form.seats.value) || 0))}</b>`;
  };
  ["seats", "travel_class"].forEach(n => form[n].addEventListener("input", updateFare));
  updateFare();
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api.put(`/bookings/${encodeURIComponent(b.booking_ref)}`, formData(form));
      Modal.close(); toast(`Booking ${b.booking_ref} updated.`); PAGES.bookings.load();
    } catch (error) { toast(error.message, "bad"); }
  });
}

function cancelModal(b) {
  const body = Modal.open("Cancel booking", `
    <p>Cancel <b>${esc(b.booking_ref)}</b> for <b>${esc(b.passenger_name)}</b>? The ${esc(b.seats)} seat(s) on
    ${esc(b.train_id)} will be released. This cannot be undone.</p>
    <div class="form-actions"><button class="btn btn-light" onclick="Modal.close()">Keep booking</button>
    <button class="btn btn-danger" id="do-cancel">Cancel booking</button></div>`);
  body.querySelector("#do-cancel").addEventListener("click", async () => {
    try {
      await api.post(`/bookings/${encodeURIComponent(b.booking_ref)}/cancel`);
      Modal.close(); toast(`Booking ${b.booking_ref} cancelled.`); PAGES.bookings.load();
    } catch (error) { toast(error.message, "bad"); }
  });
}

async function emailTicket(b, button) {
  button.disabled = true;
  try {
    const result = await api.post(`/bookings/${encodeURIComponent(b.booking_ref)}/email`);
    toast(result.message, result.email_sent ? "ok" : "warn");
    if (result.email_sent) PAGES.bookings.load();
  } catch (error) { toast(error.message, "bad"); }
  button.disabled = false;
}

async function showTicket(b) {
  const body = Modal.open(`E-ticket ${b.booking_ref}`, loading("Loading ticket…"), { wide: true });
  try {
    const html = await api.getText(`/bookings/${encodeURIComponent(b.booking_ref)}/ticket`);
    body.innerHTML = `<iframe class="ticket-frame" id="ticket-frame" title="E-ticket"></iframe>
      <div class="form-actions"><button class="btn btn-light" onclick="Modal.close()">Close</button>
      <button class="btn btn-primary" id="print-ticket">Print / save as PDF</button></div>`;
    const frame = body.querySelector("#ticket-frame");
    frame.srcdoc = html;
    body.querySelector("#print-ticket").addEventListener("click", () => frame.contentWindow.print());
  } catch (error) { body.innerHTML = errorBox(error.message); }
}
