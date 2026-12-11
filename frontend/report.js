// GM report page (Module 10): test vs comparison group on the four goals,
// the specialist's time entries, monitoring metrics, and the pilot log CSV.
// This hotel's data only (R-PRIV-02).

const GOAL_STATUS = {
  pass: { label: "Pass", color: "var(--good)" },
  fail: { label: "Fail", color: "var(--critical)" },
  not_enough_data: { label: "Not enough data", color: "var(--ink-3)" },
};
const OVERALL_TEXT = {
  pass: "All four goals met: the pilot succeeds.",
  fail: "At least one goal failed: by the rule set before the pilot, the tool does not succeed yet.",
  not_enough_data: "No goal has failed, but some goals don't have enough data yet.",
  not_a_pilot: "This run was not a pilot, so there is no comparison group. Start a run with “Pilot mode” on.",
};

async function loadReport() {
  const hotelId = hotelSelect.value;
  const grid = document.getElementById("report-grid");
  grid.innerHTML = `<div class="card span-12"><div class="spinner">Loading report…</div></div>`;
  const data = await (await fetch(`/api/hotels/${hotelId}/gm-report`)).json();
  if (hotelId !== hotelSelect.value) return;
  renderReport(data);
}

function signedPct(v) {
  if (v === null || v === undefined) return "—";
  return (v > 0 ? "+" : "") + (v * 100).toFixed(1) + "%";
}

function goalCard(g) {
  const st = GOAL_STATUS[g.status];
  const value = g.id === "G2" ? (g.value === null ? "—" : num(g.value)) : signedPct(g.value);
  return `<div class="card span-3 stat">
    <div class="stat-top"><div class="stat-label">${esc(g.id)} · ${esc(g.name)} <span class="muted">(${esc(g.kind)})</span></div></div>
    <div class="stat-value">${value}</div>
    <div class="stat-foot"><span><span class="opill"><i style="background:${st.color}"></i>${st.label}</span>
      Target: ${esc(g.target)}</span></div>
    <div class="card-sub" style="margin-top:8px">${esc(g.detail)}</div>
  </div>`;
}

function renderReport(d) {
  const grid = document.getElementById("report-grid");
  const hotelId = hotelSelect.value;
  const actions = `<div class="actions-row" style="border-top:0;margin-top:0;padding-top:0">
      <a class="btn-ghost" href="/api/hotels/${hotelId}/pilot-log.csv" download>Download pilot log (CSV)</a>
      <button class="btn-ghost" id="expire-btn" title="R-OPS-03: requests nobody confirmed by the deadline are declined automatically">Jump 25 h ahead: expire unanswered requests</button>
    </div>`;
  if (!d.goals) {
    grid.innerHTML = `<div class="card span-12"><h3 class="card-title">GM report</h3>
      <div class="card-sub">${esc(d.message || "Run the weekly plan first.")} For a comparison, start the run with “Pilot mode” on.</div>${actions}</div>`;
    bindReportActions();
    return;
  }
  const g = d.groups;
  const row = (label, key, fmt) => [label, fmt(g.test[key]), fmt(g.comparison[key])];
  const t = d.time;
  const fails = Object.entries(d.assignment_failures.by_channel);
  const m = d.monitoring;
  const verdictColor = { pass: "var(--good)", fail: "var(--critical)" }[d.overall] || "var(--ink-3)";

  grid.innerHTML = [
    `<div class="card span-12">
      <div class="card-head"><div><h3 class="card-title">Pilot verdict</h3>
        <div class="card-sub">${esc(d.success_rule)}</div></div><div class="spacer"></div>
        <span class="opill"><i style="background:${verdictColor}"></i>${esc(titleCase(d.overall))}</span></div>
      <div>${esc(OVERALL_TEXT[d.overall])}</div>
      <div class="card-sub" style="margin-top:6px">${esc(d.caveat)}</div>
      ${actions}
    </div>`,
    ...(d.pilot ? d.goals.map(goalCard) : []),
    card({
      span: 7, title: "Test group vs comparison group",
      sub: "Bookings split at random within this hotel (R-ETH-05). The comparison group gets the hotel's usual single perk.",
      body: dataTable(["Measure", "Test (tool picks)", "Comparison (usual perk)"], [
        row("Reachable bookings", "bookings", num),
        row("Offers sent or planned", "offers", num),
        row("No offer", "no_offer", num),
        row("Guest clicked accept", "accepted_clicks", num),
        row("Staff-confirmed perks", "confirmed", num),
        row("Acceptance rate (confirmed ÷ bookings)", "acceptance_rate", v => pct(v, 1)),
        row("Perk profit", "perk_profit", v => money(v)),
        row("Perk profit per booking", "profit_per_booking", v => money(v, 2)),
        row("Refunded by staff", "refunded", num),
        row("Already-full refunds (oversold)", "oversold_already_full", num),
        row("No longer available at click", "stale_offers", num),
        row("Requests waiting for staff", "requests_pending", num),
        row("Requests expired", "requests_expired", num),
      ]),
    }),
    card({
      span: 5, title: "Weekly send time",
      sub: `Specialist send time plus staff confirmation time, per booking. Weeks 1–${t.warmup_weeks} are warm-up and don't count.`,
      body: dataTable(["", "Test", "Comparison"], [
        ["Entries counted", num(t.test.entries), num(t.comparison.entries)],
        ["Minutes", num(t.test.minutes), num(t.comparison.minutes)],
        ["Bookings sent", num(t.test.bookings), num(t.comparison.bookings)],
        ["Minutes per booking", t.test.minutes_per_booking ?? "—", t.comparison.minutes_per_booking ?? "—"],
      ]) + `<form id="time-form" class="time-form">
        <div class="section-title">Log time</div>
        <label>Group <select name="group"><option value="test">Test</option><option value="comparison">Comparison</option></select></label>
        <label>Work <select name="kind"><option value="send">Weekly send</option><option value="staff_confirm">Staff confirming requests</option></select></label>
        <label>Minutes <input type="number" name="minutes" min="0" step="0.5" value="30" required></label>
        <label>Bookings <input type="number" name="bookings" min="0" value="100"></label>
        <label>Pilot week <input type="number" name="pilot_week" min="1" max="12" value="3"></label>
        <button class="btn-primary" type="submit">Add</button>
        <span class="muted" id="time-msg"></span>
      </form>`,
    }),
    card({
      span: 7, title: "Monitoring", sub: "Tracked without a pass/fail line (B7)",
      body: dataTable(["Metric", "Value"], [
        ["Stale offers (sold out between send and click)", num(m.stale_offers)],
        ["Refunds and swaps (test group)", num(m.refunds)],
        ["Requests waiting / expired", `${num(m.requests_pending)} / ${num(m.requests_expired)}`],
        ["Staff confirmation time logged", `${num(m.staff_confirm_minutes)} min`],
        ["Flagged bookings / still unreviewed", `${num(m.flagged)} / ${num(m.flagged_unreviewed)}`],
        ["No-offer share (test)", pct(m.no_offer_share, 1)],
        ["Segment-default share (test)", pct(m.segment_default_share, 1)],
        ["Acceptance, checklist answered", `${pct(m.acceptance_by_checklist.answered.acceptance_rate, 1)} of ${num(m.acceptance_by_checklist.answered.bookings)}`],
        ["Acceptance, checklist skipped", `${pct(m.acceptance_by_checklist.skipped.acceptance_rate, 1)} of ${num(m.acceptance_by_checklist.skipped.bookings)}`],
        ["Pre-arrival perk profit (test)", money(m.pre_arrival_profit_test)],
      ]),
    }),
    card({
      span: 5, title: "Assignment failures", sub: "Usual email, left out of both groups, logged by channel (R-ETH-05)",
      body: fails.length
        ? dataTable(["Channel", "Failures"], fails.map(([c, n]) => [c, n]))
        : `<div class="muted">${d.pilot ? "No assignment failures." : "Not a pilot run."}</div>`,
    }),
  ].join("");
  bindReportActions();
}

function bindReportActions() {
  const hotelId = hotelSelect.value;
  const expire = document.getElementById("expire-btn");
  if (expire) expire.onclick = async () => {
    const asOf = new Date(Date.now() + 25 * 3600 * 1000).toISOString();
    const r = await (await fetch(`/api/hotels/${hotelId}/requests/expire-overdue?as_of=${encodeURIComponent(asOf)}`, { method: "POST" })).json();
    runStatus.textContent = `${r.expired} request${r.expired === 1 ? "" : "s"} expired (not charged)`;
    setTimeout(() => { runStatus.textContent = ""; }, 6000);
    await loadPlan(hotelId);
    markChanged();
    loadReport();
  };
  const form = document.getElementById("time-form");
  if (form) form.onsubmit = async (e) => {
    e.preventDefault();
    const f = new FormData(form);
    const body = { group: f.get("group"), kind: f.get("kind"), minutes: Number(f.get("minutes")),
                   bookings: Number(f.get("bookings") || 0), pilot_week: Number(f.get("pilot_week") || 1) };
    const resp = await fetch(`/api/hotels/${hotelId}/time-entries`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (!resp.ok) { document.getElementById("time-msg").textContent = (await resp.json()).detail; return; }
    loadReport();
  };
}
