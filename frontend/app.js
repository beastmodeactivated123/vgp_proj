// App shell (sidebar, routing, hotel workspace) + Weekly plan page with the
// live, guest-by-guest run.

const SEGMENT_LABELS = {
  couple_weekend: "Couple · Weekend",
  couple_weekday: "Couple · Weekday",
  family_weekend: "Family · Weekend",
  family_weekday: "Family · Weekday",
  solo_weekend: "Solo Traveler · Weekend",
  solo_weekday: "Solo Traveler · Weekday",
  group_weekend: "Group · Weekend",
  group_weekday: "Group · Weekday",
  business: "Business Traveler",
};
const OCCASION_LABELS = {
  anniversary: "Anniversary",
  birthday: "Birthday",
  honeymoon: "Honeymoon",
  other_occasion: "Celebrating an occasion",
};
const TILE_LABELS = { no_offer: "No offer", flagged: "Flagged", "o:pending": "Staff to confirm" };
const TILE_COLORS = { no_offer: "var(--ink-3)", flagged: "var(--warning)", "o:pending": "var(--s7)" };
const STEP_ICONS = { ok: "✓", info: "i", warn: "!", fail: "✕", skip: "–" };

function segmentLabel(segment) {
  return SEGMENT_LABELS[segment] || segment.replace(/_/g, " ");
}

const hotelSelect = document.getElementById("hotel-select");
const hotelSubtitle = document.getElementById("hotel-subtitle");
const runBtn = document.getElementById("run-btn");
const runStatus = document.getElementById("run-status");
const summaryEl = document.getElementById("summary");
const bodyEl = document.getElementById("bookings-body");
const rowCountEl = document.getElementById("row-count");
const activeFilterEl = document.getElementById("active-filter");
const detailPanel = document.getElementById("detail-panel");
const detailBody = document.getElementById("detail-body");
document.getElementById("detail-close").onclick = closeDetail;
detailPanel.addEventListener("click", (e) => { if (e.target === detailPanel) closeDetail(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") { closeDetail(); if (typeof closeGuest === "function") closeGuest(); } });

let hotels = [];
let currentPlan = null;
let perkLabels = {};
let activeFilter = null; // null = all, or a perk id / "no_offer" / "flagged" / "o:pending"
let overviewDirty = true;

const ROUTES = {
  overview: { title: "Overview", sub: h => `How ${h.name}'s week looks, and what the plan is worth.` },
  plan: { title: "Weekly plan", sub: () => "Watch the agent take each guest through the rules, one at a time." },
  report: { title: "GM report", sub: h => `Pilot results for ${h.name}: the tool's picks vs. the hotel's usual perk.` },
  network: { title: "Network", sub: () => "Our team only: how one shared model learns from every hotel, week by week." },
};

function currentRoute() {
  const r = (location.hash.replace(/^#\/?/, "") || "overview");
  return ROUTES[r] ? r : "overview";
}

function currentHotel() { return hotels.find(h => h.hotel_id === hotelSelect.value) || {}; }

function applyRoute() {
  const route = currentRoute();
  document.querySelectorAll(".view").forEach(v => { v.hidden = v.id !== `view-${route}`; });
  document.querySelectorAll(".nav a").forEach(a => a.classList.toggle("active", a.dataset.route === route));
  document.getElementById("page-title").textContent = ROUTES[route].title;
  document.getElementById("page-sub").textContent = ROUTES[route].sub(currentHotel());
  // The team view sits outside every hotel workspace (R-PRIV-04).
  document.body.classList.toggle("team-view", route === "network");
  if (route === "network") loadNetwork();
  if (route === "overview") loadOverview(hotelSelect.value, overviewDirty);
  if (route === "plan") renderPlanPage(null);
  if (route === "report") loadReport();
  hydrateCharts();
}
window.addEventListener("hashchange", () => { closeDetail(); applyRoute(); });

async function loadHotels() {
  hotels = await (await fetch("/api/hotels")).json();
  hotelSelect.innerHTML = hotels.map(h => `<option value="${h.hotel_id}">${esc(h.name)}</option>`).join("");
  let saved = null;
  try { saved = localStorage.getItem("vgp-hotel"); } catch (e) { /* storage unavailable */ }
  hotelSelect.value = hotels.some(h => h.hotel_id === saved) ? saved : (hotels[0] || {}).hotel_id;
  await selectHotel(hotelSelect.value);
}

function updateWorkspace() {
  const h = currentHotel();
  document.getElementById("hotel-name").textContent = h.name || "";
  hotelSubtitle.textContent = h.city ? `${h.city} · ${h.hotel_id}` : "";
  document.getElementById("hotel-avatar").textContent = (h.name || "?").split(/\s+/).map(w => w[0]).filter(c => /[A-Z]/i.test(c)).slice(0, 2).join("");
}

async function selectHotel(hotelId) {
  stopLiveLoop();
  try { localStorage.setItem("vgp-hotel", hotelId); } catch (e) { /* storage unavailable */ }
  updateWorkspace();
  activeFilter = null;
  overviewDirty = true;
  dashboardCache.overview = null;
  lastLiveRow = null;
  await loadPlan(hotelId);
  applyRoute();
}

async function loadPlan(hotelId) {
  const resp = await fetch(`/api/hotels/${hotelId}/plan`);
  currentPlan = await resp.json();
  if (currentPlan) buildPerkLabels();
  updateNavCount();
  if (currentRoute() === "plan") renderPlanPage(null);
}

function markChanged() {
  overviewDirty = true;
  updateNavCount();
  refreshOverviewSoon();
}

function updateNavCount() {
  const el = document.getElementById("nav-flag-count");
  const rows = currentPlan ? Object.values(currentPlan.rows) : [];
  const held = rows.filter(r => r.outcome === "held").length;
  const pending = rows.filter(r => r.outcome === "pending").length;
  const n = held + pending;
  el.hidden = !n;
  el.textContent = n;
  el.title = `${held} held for your review · ${pending} waiting for staff to confirm`;
}

function buildPerkLabels() {
  perkLabels = {};
  for (const row of Object.values(currentPlan.rows)) {
    for (const p of row.eligible || []) perkLabels[p.perk] = p.short_name || titleCase(p.perk);
  }
}

function perkLabel(perkId) {
  return perkLabels[perkId] || perkName(perkId);
}

function expectedProfitFor(row) {
  const d = row.decision;
  if (!d || !d.perk) return null;
  if (d.expected_profit !== undefined && d.expected_profit !== null) return d.expected_profit;
  const perkEntry = (row.eligible || []).find(p => p.perk === d.perk);
  const likelihood = (row.likelihoods || {})[d.perk];
  if (perkEntry && likelihood !== undefined) return Math.round((perkEntry.price - perkEntry.cost) * likelihood * 100) / 100;
  return null;
}

function rowsInOrder() {
  // Newest first: rows are stored in processing order.
  return currentPlan ? Object.values(currentPlan.rows).reverse() : [];
}

// =====================================================================
// LIVE RUN
// =====================================================================

const SPEEDS = {
  "1": { label: "1×", delay: 1800, batch: 1, stagger: 150 },
  "3": { label: "3×", delay: 600, batch: 1, stagger: 50 },
  "10": { label: "10×", delay: 150, batch: 1, stagger: 0 },
  "max": { label: "Max", delay: 0, batch: 15, stagger: 0 },
};
const live = { running: false, paused: false, speed: "1", timer: null, busy: false, pilot: false };
let lastLiveRow = null;

function runInfo() {
  const run = currentPlan && currentPlan.run;
  if (!run || run.mode !== "live") return null;
  return { cursor: run.cursor, total: run.total, done: run.cursor >= run.total };
}

function stopLiveLoop() {
  live.running = false;
  live.paused = false;
  clearTimeout(live.timer);
}

async function startLiveRun() {
  stopLiveLoop();
  if (currentRoute() !== "plan") location.hash = "#/plan";
  runBtn.disabled = true;
  runStatus.textContent = "Starting…";
  const hotelId = hotelSelect.value;
  await fetch(`/api/hotels/${hotelId}/run/start?pilot=${live.pilot ? "true" : "false"}`, { method: "POST" });
  await loadPlan(hotelId);
  lastLiveRow = null;
  activeFilter = null;
  live.running = true;
  live.paused = false;
  runBtn.disabled = false;
  runStatus.textContent = "";
  markChanged();
  renderPlanPage(null);
  liveTick();
}

async function stepOnce(count) {
  const hotelId = hotelSelect.value;
  const resp = await fetch(`/api/hotels/${hotelId}/run/step?count=${count}`, { method: "POST" });
  if (!resp.ok) { stopLiveLoop(); runStatus.textContent = "Run stopped."; return null; }
  const data = await resp.json();
  if (hotelId !== hotelSelect.value) return null;
  for (const row of data.rows) {
    delete currentPlan.rows[row.booking_id];
    currentPlan.rows[row.booking_id] = row;
    for (const p of row.eligible || []) perkLabels[p.perk] = p.short_name || titleCase(p.perk);
  }
  currentPlan.summary = data.summary;
  currentPlan.run.cursor = data.cursor;
  currentPlan.forced_request_only = data.forced_request_only;
  if (data.rows.length) lastLiveRow = data.rows[data.rows.length - 1];
  markChanged();
  return data;
}

async function liveTick() {
  if (!live.running || live.paused || live.busy) return;
  live.busy = true;
  const sp = SPEEDS[live.speed];
  const data = await stepOnce(sp.batch);
  live.busy = false;
  if (!data) return;
  renderPlanPage(sp.stagger);
  if (data.done) {
    live.running = false;
    runStatus.textContent = "";
    renderPlanPage(null);
    return;
  }
  live.timer = setTimeout(liveTick, sp.delay);
}

function pauseLive() { live.paused = true; clearTimeout(live.timer); renderRunPanel(); }
function resumeLive() { if (!runInfo() || runInfo().done) return; live.running = true; live.paused = false; renderRunPanel(); liveTick(); }
async function stepLive() {
  const info = runInfo();
  if (!info || info.done || live.busy) return;
  live.running = true; live.paused = true; clearTimeout(live.timer);
  live.busy = true;
  const data = await stepOnce(1);
  live.busy = false;
  if (data && data.done) live.running = false;
  renderPlanPage(SPEEDS["1"].stagger);
}
async function finishLive() {
  const info = runInfo();
  if (!info || info.done) return;
  clearTimeout(live.timer);
  live.paused = true;
  runStatus.textContent = "Finishing…";
  while (live.busy) await new Promise(r => setTimeout(r, 50));
  live.busy = true;
  await stepOnce(500);
  live.busy = false;
  live.running = false;
  runStatus.textContent = "";
  renderPlanPage(null);
}

function outcomeCounts() {
  const c = {};
  for (const r of Object.values(currentPlan ? currentPlan.rows : {})) c[r.outcome] = (c[r.outcome] || 0) + 1;
  return c;
}

function renderRunPanel() {
  const panel = document.getElementById("run-panel");
  const info = runInfo();
  const arrivals = dashboardCache.overview ? dashboardCache.overview.kpis.arrivals : null;
  if (!info) {
    panel.innerHTML = `<div class="run-head">
      <div><div class="run-title">Live weekly run</div>
        <div class="card-sub">Take each of this week's ${arrivals ? num(arrivals) + " " : ""}guests through the whole flow, one at a time: rules, model, choice, review, email, the guest's answer, and confirmation.</div></div>
      <div class="run-controls">${pilotToggleHTML()}<button class="btn-primary" data-live="start">${ICON_PLAY} Start live run</button></div>
    </div>`;
    bindRunControls(panel);
    return;
  }
  const counts = outcomeCounts();
  const processed = Object.values(currentPlan.rows).filter(r => !r.added_live).length;
  const remaining = Math.max(0, info.total - info.cursor);
  const parts = OUTCOME_ORDER.filter(o => counts[o]).map(o => `<i class="mark" style="flex:${counts[o]} 1 0;background:${OUTCOME_META[o].color}"
      ${tipAttr(tipHTML(OUTCOME_META[o].label, [[OUTCOME_META[o].color, "Bookings", counts[o]]]))}></i>`).join("");
  const state = info.done ? "Run complete" : live.paused ? "Paused" : live.running ? "Running" : "Stopped";
  const failures = OUTCOME_ORDER.filter(o => OUTCOME_META[o].fail).reduce((s, o) => s + (counts[o] || 0), 0);
  const controls = info.done
    ? `${pilotToggleHTML()}<button class="btn-primary" data-live="start">${ICON_PLAY} Run again</button>`
    : `${live.running && !live.paused
          ? `<button class="btn-ghost" data-live="pause">${ICON_PAUSE} Pause</button>`
          : `<button class="btn-primary" data-live="resume">${ICON_PLAY} ${processed ? "Resume" : "Play"}</button>`}
       <button class="btn-ghost" data-live="step">${ICON_STEP} Next guest</button>
       <div class="speed" role="group" aria-label="Speed">${Object.entries(SPEEDS).map(([k, v]) =>
          `<button data-speed="${k}" class="${live.speed === k ? "on" : ""}">${v.label}</button>`).join("")}</div>
       <button class="btn-ghost" data-live="finish">Finish now</button>`;
  panel.innerHTML = `<div class="run-head">
      <div><div class="run-title"><span class="run-dot ${state === "Running" ? "on" : ""}"></span>${state}
        <span class="run-count">${num(info.cursor)} <span class="muted">of</span> ${num(info.total)} guests</span></div>
        <div class="card-sub">${remaining ? `${num(remaining)} left in the queue.` : "Every guest has been processed."}
          ${failures ? `<b>${num(failures)}</b> declined, failed or skipped so far.` : ""}</div></div>
      <div class="run-controls">${controls}</div>
    </div>
    <div class="segbar tall run-bar">${parts}${remaining ? `<i class="rest" style="flex:${remaining} 1 0"></i>` : ""}</div>
    <div class="outcome-chips">${OUTCOME_ORDER.filter(o => counts[o]).map(o =>
      `<button class="ochip ${activeFilter === "o:" + o ? "on" : ""}" data-filter="o:${o}"><i style="background:${OUTCOME_META[o].color}"></i>${esc(OUTCOME_META[o].label)}<b>${num(counts[o])}</b></button>`).join("")}</div>`;
  bindRunControls(panel);
}

// Pilot mode (Module 2): split guests at random into a test group (tool picks)
// and a comparison group (hotel's usual perk), for the GM report.
function pilotToggleHTML() {
  return `<label class="pilot-toggle" title="Pilot only: random test/comparison split within this hotel (R-ETH-05)">
    <input type="checkbox" data-pilot ${live.pilot ? "checked" : ""}> Pilot mode</label>`;
}

function bindRunControls(panel) {
  panel.querySelectorAll("[data-pilot]").forEach(b => b.onchange = () => { live.pilot = b.checked; });
  panel.querySelectorAll("[data-live]").forEach(b => b.onclick = () => ({
    start: startLiveRun, pause: pauseLive, resume: resumeLive, step: stepLive, finish: finishLive,
  })[b.dataset.live]());
  panel.querySelectorAll("[data-speed]").forEach(b => b.onclick = () => { live.speed = b.dataset.speed; renderRunPanel(); });
  panel.querySelectorAll("[data-filter]").forEach(b => b.onclick = () => {
    activeFilter = activeFilter === b.dataset.filter ? null : b.dataset.filter;
    renderPlanPage(null);
  });
}

function traitChips(profile) {
  const c = profile.checklist;
  const chips = [segmentLabel(profile.segment), `${profile.nights} night${profile.nights === 1 ? "" : "s"}`];
  if (profile.occasion_tag) chips.push(OCCASION_LABELS[profile.occasion_tag]);
  if (!c) chips.push("Checklist skipped");
  else {
    if (c.arriving_by && c.arriving_by !== "not_sure") chips.push(`Arriving by ${c.arriving_by}`);
    if (c.traveling_with_pet === "yes") chips.push("Bringing a pet");
    if ((c.interests || []).length) chips.push("Likes " + c.interests.map(i => i.replace(/_/g, " ")).join(", "));
  }
  if (profile.children) chips.push(`${profile.children} child${profile.children === 1 ? "" : "ren"}`);
  if (profile.rate_plan === "non_refundable") chips.push("Non-refundable rate");
  if (profile.loyalty_member) chips.push("Loyalty member");
  if (profile.returning) chips.push("Returning");
  return chips.map(t => `<span class="tchip">${esc(t)}</span>`).join("");
}

function stepperHTML(timeline, stagger) {
  return `<ol class="stepper ${stagger ? "animate" : ""}">${(timeline || []).map((s, i) => `
    <li class="st st-${s.status}" style="${stagger ? `animation-delay:${i * stagger}ms` : ""}">
      <span class="st-dot">${STEP_ICONS[s.status] || "·"}</span>
      <div class="st-body"><div class="st-title">${esc(s.title)}${s.rule && s.status !== "skip" ? ` <span class="rule-id">${esc(s.rule)}</span>` : ""}</div>
        <div class="st-detail">${esc(s.detail)}</div></div>
    </li>`).join("")}</ol>`;
}

function renderNowCard(stagger) {
  const el = document.getElementById("now-card");
  const row = lastLiveRow;
  if (!row) {
    el.innerHTML = `<div class="card-head"><div><h3 class="card-title">Now processing</h3><div class="card-sub">Each step the agent takes, with the rule behind it.</div></div></div>
      ${lockedState("Nothing running yet", "Start the live run, or add a guest yourself.")}`;
    return;
  }
  const d = row.decision || {};
  el.innerHTML = `<div class="card-head"><div><h3 class="card-title">Now processing <button class="booking-link" data-open="${row.booking_id}">${row.booking_id}</button></h3>
      <div class="tchips">${traitChips(row.profile)}</div></div><div class="spacer"></div>${outcomePill(row.outcome)}</div>
    ${stepperHTML(row.timeline, stagger)}
    ${d.perk ? `<div class="now-foot"><span class="perk-cell">${perkIcon(d.perk)}${esc(perkName(d.perk))}</span>
      <span class="muted">${esc(d.reason || "")}</span></div>` : ""}`;
  el.querySelector("[data-open]").onclick = () => openDetail(row.booking_id);
}

function renderFeedCard() {
  const el = document.getElementById("feed-card");
  const rows = rowsInOrder().slice(0, 9);
  el.innerHTML = `<div class="card-head"><div><h3 class="card-title">Live activity</h3><div class="card-sub">Newest first. Click a guest for the full story.</div></div></div>
    ${rows.length ? `<div class="feed">${rows.map((r, i) => {
      const d = r.decision || {};
      return `<button class="feed-row ${i === 0 ? "new" : ""}" data-open="${r.booking_id}">
        <span class="feed-id">${r.booking_id}</span>
        <span class="feed-main"><span class="feed-seg">${esc(segmentLabel(r.profile.segment))}${r.added_live ? ' <span class="live-tag">Added live</span>' : ""}</span>
          <span class="feed-perk">${d.perk ? `${perkIcon(d.perk)}${esc(perkName(d.perk))}` : '<span class="muted">No perk</span>'}</span></span>
        ${outcomePill(r.outcome)}
      </button>`;
    }).join("")}</div>` : lockedState("No activity yet", "Guests appear here as they're processed.")}`;
  el.querySelectorAll("[data-open]").forEach(b => b.onclick = () => openDetail(b.dataset.open));
}

function renderPlanPage(stagger) {
  renderRunPanel();
  renderNowCard(stagger);
  renderFeedCard();
  render();
}

// =====================================================================
// PLAN TABLE
// =====================================================================

function render() {
  if (!currentPlan || !Object.keys(currentPlan.rows).length) { renderEmpty(); return; }
  renderSummary();
  renderFilterBar();
  renderTable();
}

function renderEmpty() {
  summaryEl.innerHTML = "";
  activeFilterEl.textContent = "";
  rowCountEl.textContent = "";
  bodyEl.innerHTML = `<tr class="empty-row"><td colspan="7"><b>No perks offered yet.</b><br>Start the live run, or add a guest, to see offers here.</td></tr>`;
}

function renderSummary() {
  const s = { ...(currentPlan.summary || {}) };
  delete s.unreachable;
  // Counted from the rows, so it shrinks as staff work through the list.
  const pendingCount = pendingRows().length;
  if (pendingCount || activeFilter === "o:pending") s["o:pending"] = pendingCount;
  const entries = Object.entries(s).sort((a, b) => {
    const special = ["o:pending", "no_offer", "flagged"];
    const sa = special.indexOf(a[0]), sb = special.indexOf(b[0]);
    if (sa >= 0 || sb >= 0) return (sa < 0 ? -1 : sa) - (sb < 0 ? -1 : sb);
    return b[1] - a[1];
  });
  summaryEl.innerHTML = entries.map(([k, v]) => {
    const label = TILE_LABELS[k] || perkLabel(k);
    const color = TILE_COLORS[k] || perkColor(k);
    return `<button class="tile ${activeFilter === k ? "active" : ""}" data-filter="${k}">
      ${TILE_LABELS[k] ? `<span class="dot" style="background:${color}"></span>` : perkIcon(k)}
      <span><div class="n">${v}</div><div class="label">${esc(label)}</div></span>
    </button>`;
  }).join("");
  summaryEl.querySelectorAll("[data-filter]").forEach(el => {
    el.addEventListener("click", () => {
      activeFilter = activeFilter === el.dataset.filter ? null : el.dataset.filter;
      renderPlanPage(null);
    });
  });
}

function pendingRows() {
  // Oldest request first, so staff work through them in the order guests accepted.
  return currentPlan ? Object.values(currentPlan.rows).filter(r => r.outcome === "pending") : [];
}

function filterLabel(f) {
  if (f.startsWith("o:")) return OUTCOME_META[f.slice(2)].label;
  return TILE_LABELS[f] || perkLabel(f);
}

function renderFilterBar() {
  if (!activeFilter) { activeFilterEl.textContent = ""; return; }
  const walk = activeFilter === "o:pending" && pendingRows().length
    ? `<button class="small primary" id="walk-pending">Confirm one by one →</button>` : "";
  activeFilterEl.innerHTML = `Showing: <strong>${esc(filterLabel(activeFilter))}</strong><span class="clear-filter" id="clear-filter">Clear</span>${walk}`;
  document.getElementById("clear-filter").onclick = () => { activeFilter = null; renderPlanPage(null); };
  if (walk) document.getElementById("walk-pending").onclick = () => openDetail(pendingRows()[0].booking_id);
}

function rowMatchesFilter(row) {
  if (!activeFilter) return true;
  if (activeFilter.startsWith("o:")) return row.outcome === activeFilter.slice(2);
  if (activeFilter === "flagged") return (row.flags || []).length > 0;
  if (activeFilter === "no_offer") return row.decision && row.decision.source === "no_offer";
  return row.decision && row.decision.perk === activeFilter;
}

function renderTable() {
  const rows = rowsInOrder();
  const visible = rows.filter(rowMatchesFilter);
  rowCountEl.textContent = `${visible.length} of ${rows.length} bookings`;
  bodyEl.innerHTML = visible.map(renderRow).join("");
  bodyEl.querySelectorAll("[data-open]").forEach(el => {
    el.addEventListener("click", () => openDetail(el.dataset.open));
  });
}

function renderRow(row) {
  const decision = row.decision;
  let perkCell = "&mdash;";
  let priceCell = "";
  let profitCell = "";

  if (row.status !== "unreachable" && decision) {
    if (decision.source === "no_offer") {
      perkCell = `<span class="muted">No offer</span>`;
    } else {
      const perkEntry = (row.eligible || []).find(p => p.perk === decision.perk) || {};
      perkCell = `<span class="perk-cell">${perkIcon(decision.perk)}${esc(perkLabel(decision.perk))}</span>` +
        (decision.source === "segment_default" ? ' <span class="muted">(default)</span>' : "") +
        (row.group === "comparison" ? ' <span class="muted">(usual · comparison)</span>' : "") +
        (row.group === "unassigned" ? ' <span class="muted">(usual · not assigned)</span>' : "");
      priceCell = perkEntry.price ? `$${perkEntry.price}` : "";
      const expected = expectedProfitFor(row);
      profitCell = expected !== null ? `<b>${money(expected, 2)}</b>` : "";
    }
  }

  const occasionBadge = row.profile.occasion_tag ? `<div class="sub">${OCCASION_LABELS[row.profile.occasion_tag]}</div>` : "";

  return `
    <tr class="${(row.flags || []).length ? "flagged" : ""}">
      <td><button class="booking-link" data-open="${row.booking_id}">${row.booking_id}</button>${row.added_live ? '<div class="live-tag">Added live</div>' : ""}</td>
      <td class="guest-cell">
        <div class="segment">${segmentLabel(row.profile.segment)}</div>
        <div class="sub">${row.profile.nights} night${row.profile.nights === 1 ? "" : "s"} · arrives ${row.profile.arrival}</div>
        ${occasionBadge}
      </td>
      <td>${perkCell}</td>
      <td>${priceCell}</td>
      <td>${profitCell}</td>
      <td>${outcomePill(row.outcome)}</td>
      <td>${(row.flags || []).map(f => `<span class="pill flag">${titleCase(f)}</span>`).join("")}</td>
    </tr>
  `;
}

// =====================================================================
// DETAIL MODAL
// =====================================================================

function closeDetail() {
  detailPanel.classList.add("hidden");
  detailBody.innerHTML = "";
}

function openDetail(bookingId) {
  if (!currentPlan || !currentPlan.rows[bookingId]) return;
  renderDetail(bookingId);
  detailPanel.classList.remove("hidden");
}

function compareTableRows(row, allowSwap) {
  const decision = row.decision;
  const sorted = [...(row.eligible || [])].sort((a, b) => (expectedProfitForPerk(row, b.perk) ?? -1) - (expectedProfitForPerk(row, a.perk) ?? -1));
  return sorted.map(p => {
    const profit = p.price - p.cost;
    const likelihood = row.likelihoods[p.perk];
    const expected = likelihood !== undefined ? Math.round(profit * likelihood * 100) / 100 : null;
    const isChosen = decision && decision.perk === p.perk;
    const statusNote = p.status === "request_only" ? "request-only" : (p.open === false ? "full" : "");
    return `
      <tr class="${isChosen ? "chosen" : ""}">
        <td><span class="perk-cell">${perkIcon(p.perk)}${esc(p.short_name)}${isChosen ? " ★" : ""}</span></td>
        <td>$${p.price}</td>
        <td>$${p.cost}</td>
        <td>$${profit}</td>
        <td>${likelihood !== undefined ? likelihood.toFixed(2) : "—"}</td>
        <td>${expected !== null ? "$" + expected : "—"}</td>
        <td class="status-note">${statusNote}
          ${!isChosen && allowSwap ? `<button class="small" data-use-perk="${p.perk}">Use this</button>` : ""}
        </td>
      </tr>`;
  }).join("");
}

function expectedProfitForPerk(row, perkId) {
  const p = (row.eligible || []).find(e => e.perk === perkId);
  const l = (row.likelihoods || {})[perkId];
  if (!p || l === undefined) return null;
  return (p.price - p.cost) * l;
}

function renderDetail(bookingId) {
  const row = currentPlan.rows[bookingId];
  const profile = row.profile;
  const decision = row.decision;

  const badges = [];
  if (row.added_live) badges.push(`<span class="badge live">Added live</span>`);
  if (row.group) badges.push(`<span class="badge">${{ test: "Pilot: test group", comparison: "Pilot: comparison group", unassigned: "Pilot: assignment failed" }[row.group]}</span>`);
  if (profile.occasion_tag) badges.push(`<span class="badge occasion">${OCCASION_LABELS[profile.occasion_tag]}</span>`);
  if (profile.vip) badges.push(`<span class="badge vip">VIP</span>`);
  if (profile.returning) badges.push(`<span class="badge returning">Returning guest</span>`);
  (row.flags || []).forEach(f => badges.push(`<span class="badge flag">${titleCase(f)}</span>`));

  const removedHtml = [...(row.removed || []), ...(row.not_applicable || [])].length
    ? [...(row.removed || []), ...(row.not_applicable || [])].map(r => `<div class="item"><span class="rule-id">${esc(r.rule)}</span> ${esc(perkLabel(r.perk))}: ${esc(r.why)}</div>`).join("")
    : `<div class="item">Nothing removed. Every catalog perk was eligible.</div>`;

  const canSwap = !row.email && !row.acceptance && (!row.group || row.group === "test");
  let bodyHtml = `
    <div class="detail-header">
      <div>
        <h2>${bookingId} ${outcomePill(row.outcome)}</h2>
        <div class="muted">${segmentLabel(profile.segment)} · arrives ${profile.arrival} · ${profile.nights} night${profile.nights === 1 ? "" : "s"} · booked ${profile.lead_days}d ahead</div>
      </div>
    </div>
    <div class="badge-row">${badges.join("") || '<span class="muted">No special flags</span>'}</div>
    <div class="tchips" style="margin-bottom:14px">${traitChips(profile)}</div>
    ${noteScanHTML(row.note_scan, (row.raw_booking || {}).note_text)}
    <div class="section-title">What happened, step by step</div>
    ${stepperHTML(row.timeline, 0)}
  `;

  if (row.status !== "unreachable") {
    bodyHtml += `<div class="reason-box">${esc((decision && decision.reason) || "No reason recorded.")}</div>`;
    if ((row.eligible || []).length) {
      bodyHtml += `
      <div class="section-title">Profit comparison across eligible perks</div>
      <table class="compare-table">
        <thead><tr><th>Perk</th><th>Price</th><th>Cost</th><th>Profit</th><th>Likelihood</th><th>Expected profit</th><th></th></tr></thead>
        <tbody>${compareTableRows(row, canSwap)}</tbody>
      </table>`;
    }
    bodyHtml += `
      <div class="section-title">Removed and not applicable</div>
      <div class="removed-list">${removedHtml}</div>
      <div class="actions-row" id="detail-actions"></div>
      <div id="email-area">${row.email && row.email.body ? emailPreviewHTML(row.email) : ""}</div>
      <div id="narration-area" class="narration-area">${row.agent ? narrationHTML(row.agent) : ""}</div>`;
  }

  detailBody.innerHTML = bodyHtml;
  if (row.status !== "unreachable") {
    renderActions(row);
    bindCompareUseButtons(row);
  }
}

function emailPreviewHTML(email) {
  return `<div class="email-preview"><strong>Sent:</strong> ${esc(email.body)}
    ${email.urgency_flags && email.urgency_flags.length ? `<div class="urgency-warning">⚠ Template flagged for review: contains "${esc(email.urgency_flags.join(", "))}" (R-UX-04)</div>` : ""}</div>`;
}

function narrationHTML(agent) {
  return `<div class="section-title">Agent walkthrough <span class="rule-id">${agent.narrator === "llm" ? "AI agent" : "Rule-based narrator"}</span></div>` +
    agent.narration.map(line => `<div class="narration-line">${esc(line)}</div>`).join("");
}

function bindCompareUseButtons(row) {
  detailBody.querySelectorAll("[data-use-perk]").forEach(btn => {
    btn.addEventListener("click", async () => {
      const updated = await postJSON(`/bookings/${row.booking_id}/review`, { approved: true, override_perk: btn.dataset.usePerk });
      applyRowUpdate(updated);
    });
  });
}

async function postJSON(path, body) {
  const resp = await fetch(`/api/hotels/${hotelSelect.value}${path}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined,
  });
  return resp.json();
}

function applyRowUpdate(updated) {
  if (!updated || !updated.booking_id) return;
  currentPlan.rows[updated.booking_id] = updated;
  if (lastLiveRow && lastLiveRow.booking_id === updated.booking_id) lastLiveRow = updated;
  markChanged();
  renderPlanPage(null);
  if (!detailPanel.classList.contains("hidden")) renderDetail(updated.booking_id);
}

function renderActions(row) {
  const actionsEl = document.getElementById("detail-actions");
  const o = row.outcome;
  const b = [];
  if (o === "held") b.push(`<button class="small primary" data-act="approve-send">Approve and send</button>`);
  if (o === "ready") b.push(`<button class="small primary" data-act="send">Send offer</button>`);
  if (o === "ready" || o === "sent") {
    b.push(`<button class="small" data-act="accept">Guest accepts</button>`);
    b.push(`<button class="small" data-act="decline">Guest declines</button>`);
    b.push(`<button class="small" data-act="simulate">Let the simulator decide</button>`);
  }
  const queue = pendingRows();
  if (o === "pending") {
    b.push(`<span class="walk-pos">${queue.length} request${queue.length === 1 ? "" : "s"} left to confirm</span>`);
    b.push(`<button class="small primary" data-act="staff-yes">Staff confirms</button>`);
    b.push(`<button class="small danger" data-act="staff-no">Let request expire</button>`);
    if (queue.length > 1) b.push(`<button class="small" data-act="next-pending">Skip to next →</button>`);
  } else if (activeFilter === "o:pending" && queue.length) {
    b.push(`<button class="small primary" data-act="next-pending">Next request to confirm →</button>`);
  } else if (activeFilter === "o:pending") {
    b.push(`<span class="walk-pos done">All requests handled ✓</span>`);
  }
  if (o === "confirmed") {
    b.push(`<select class="small" id="refund-reason" aria-label="Refund reason">
      <option value="already_full">Already full</option><option value="guest_changed_plans">Guest changed plans</option>
      <option value="service_problem">Service problem</option><option value="other">Other</option></select>
      <button class="small danger" data-act="refund">Staff refund</button>`);
  }
  if (row.acceptance && row.acceptance.guest_message) b.push(`<span class="muted">Guest sees: “${esc(row.acceptance.guest_message)}”</span>`);
  if (!row.agent) b.push(`<button class="small" data-act="narrate">Narrate (agent walkthrough)</button>`);
  actionsEl.innerHTML = b.join(" ");

  const act = {
    "approve-send": async () => { await postJSON(`/bookings/${row.booking_id}/review`, { approved: true, override_perk: null }); applyRowUpdate(await postJSON(`/bookings/${row.booking_id}/send-email`)); },
    send: async () => applyRowUpdate(await postJSON(`/bookings/${row.booking_id}/send-email`)),
    accept: async () => applyRowUpdate(await postJSON(`/bookings/${row.booking_id}/respond`, { action: "accept" })),
    decline: async () => applyRowUpdate(await postJSON(`/bookings/${row.booking_id}/respond`, { action: "decline" })),
    simulate: async () => applyRowUpdate(await postJSON(`/bookings/${row.booking_id}/respond`, { action: "simulate" })),
    "staff-yes": async () => staffDecision(row, true),
    "staff-no": async () => staffDecision(row, false),
    "next-pending": async () => {
      const q = pendingRows();
      const i = q.findIndex(r => r.booking_id === row.booking_id);
      openDetail(q[(i + 1) % q.length].booking_id);
    },
    narrate: () => narrate(hotelSelect.value, row.booking_id),
    refund: async () => applyRowUpdate(await postJSON(`/bookings/${row.booking_id}/refund`,
      { reason: document.getElementById("refund-reason").value })),
  };
  actionsEl.querySelectorAll("[data-act]").forEach(btn => btn.onclick = async () => {
    actionsEl.querySelectorAll("button").forEach(x => x.disabled = true);
    await act[btn.dataset.act]();
  });
}

// Staff confirm or let a request expire, then move straight to the next one,
// so the walkthrough needs one click per guest. Profit for a request-only perk
// counts on the Overview only once staff confirm it (R-OPS-03).
async function staffDecision(row, confirmed) {
  const before = pendingRows().map(r => r.booking_id);
  applyRowUpdate(await postJSON(`/bookings/${row.booking_id}/staff-confirm`, { confirmed }));
  if (activeFilter !== "o:pending") return;
  const left = pendingRows();
  if (!left.length) return;  // detail stays open on the last one, showing "All requests handled"
  const after = before.slice(before.indexOf(row.booking_id) + 1).find(id => left.some(r => r.booking_id === id));
  openDetail(after || left[0].booking_id);
}

// What the note rule found, with the matching words highlighted. Shown to the
// specialist only; no model ever receives the note (R-PRIV-01, R-ETH-07).
const NOTE_KIND = {
  occasion: { label: "Occasion tag", cls: "ok" },
  sensitive: { label: "Sensitive", cls: "warn" },
  injection: { label: "Injection attempt", cls: "bad" },
  vulgar: { label: "Vulgar language", cls: "bad" },
};
function highlightNote(text, matches) {
  const spans = [];
  const low = text.toLowerCase();
  for (const m of matches) {
    const term = (m.term || "").toLowerCase();
    if (!term) continue;
    let i = low.indexOf(term);
    while (i >= 0) { spans.push([i, i + term.length, m.kind]); i = low.indexOf(term, i + term.length); }
  }
  spans.sort((a, b) => a[0] - b[0] || b[1] - a[1]);
  let out = "", pos = 0;
  for (const [s, e, kind] of spans) {
    if (s < pos) continue;
    out += esc(text.slice(pos, s)) + `<mark class="nm-${kind}">${esc(text.slice(s, e))}</mark>`;
    pos = e;
  }
  return out + esc(text.slice(pos));
}
function noteScanHTML(scan, noteText) {
  if (!scan || !scan.has_note) return "";
  const chips = [];
  if (scan.occasion_tag) chips.push(`<span class="nchip ok">✓ Found tag: ${esc(OCCASION_LABELS[scan.occasion_tag] || scan.occasion_tag)}</span>`);
  if (scan.sensitive_flag) chips.push(`<span class="nchip warn">Sensitive · review <span class="rule-id">R-ETH-01</span></span>`);
  if (scan.non_english_flag) chips.push(`<span class="nchip warn">Not English · review <span class="rule-id">R-ETH-06</span></span>`);
  if (scan.injection_flag) chips.push(`<span class="nchip bad">⚠ Injection attempt blocked · review <span class="rule-id">R-ETH-07</span></span>`);
  if (scan.vulgar_flag) chips.push(`<span class="nchip bad">⚠ Vulgar language · review <span class="rule-id">R-ETH-07</span></span>`);
  if (!chips.length) chips.push(`<span class="nchip">No tags found</span>`);
  const kinds = [...new Set((scan.matches || []).map(m => m.kind))];
  return `<div class="note-scan">
    <div class="section-title" style="margin-top:0">Special request note · scanned by a rule</div>
    ${noteText ? `<div class="note-text">“${highlightNote(noteText, scan.matches || [])}”</div>` : ""}
    <div class="nchips">${chips.join("")}</div>
    ${kinds.length ? `<div class="legend">${kinds.map(k => `<span><mark class="nm-${k}">&nbsp;&nbsp;</mark>${NOTE_KIND[k].label}</span>`).join("")}</div>` : ""}
    <div class="hint">The AI agent never sees this text. It only gets the tags above, so instructions in a note can't change the perk or the price (R-PRIV-01, RT-INJ-01).</div>
  </div>`;
}

async function narrate(hotelId, bookingId) {
  const area = document.getElementById("narration-area");
  area.innerHTML = `<div class="section-title">Agent walkthrough</div><div class="spinner">Calling the coordinator agent (up to about 25s on a free model)…</div>`;
  try {
    const resp = await fetch(`/api/hotels/${hotelId}/bookings/${bookingId}/narrate`);
    const data = await resp.json();
    area.innerHTML = `<div class="section-title">Agent walkthrough</div>` +
      data.narration.map(line => `<div class="narration-line">${esc(line)}</div>`).join("");
  } catch (err) {
    area.innerHTML = `<div class="section-title">Agent walkthrough</div><div class="narration-line">Narration failed: ${esc(err)}</div>`;
  }
}

const ICON_PLAY = `<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M7 4.5v15a1 1 0 0 0 1.5.86l12.5-7.5a1 1 0 0 0 0-1.72L8.5 3.64A1 1 0 0 0 7 4.5z"/></svg>`;
const ICON_PAUSE = `<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="4" width="4" height="16" rx="1"/><rect x="14" y="4" width="4" height="16" rx="1"/></svg>`;
const ICON_STEP = `<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M5 5.5v13a1 1 0 0 0 1.5.86L16 13.5V18a1 1 0 0 0 2 0V6a1 1 0 0 0-2 0v4.5L6.5 4.64A1 1 0 0 0 5 5.5z"/></svg>`;

hotelSelect.addEventListener("change", () => selectHotel(hotelSelect.value));
runBtn.addEventListener("click", () => startLiveRun());
