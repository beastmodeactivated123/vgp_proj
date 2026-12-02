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

const TILE_LABELS = { no_offer: "No offer", flagged: "Flagged", unreachable: "Unreachable" };

function segmentLabel(segment) {
  return SEGMENT_LABELS[segment] || segment.replace(/_/g, " ");
}

function titleCase(s) {
  return s.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase());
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

let currentPlan = null;
let perkLabels = {};
let activeFilter = null; // null = all, or a perk id / "no_offer" / "flagged" / "unreachable"

async function loadHotels() {
  const hotels = await (await fetch("/api/hotels")).json();
  hotelSelect.innerHTML = hotels.map(h => `<option value="${h.hotel_id}">${h.name}</option>`).join("");
  hotelSelect.dataset.meta = JSON.stringify(hotels);
  if (hotels.length) {
    hotelSelect.value = hotels[0].hotel_id;
    await loadPlan(hotels[0].hotel_id);
  }
}

function updateSubtitle() {
  const hotels = JSON.parse(hotelSelect.dataset.meta || "[]");
  const h = hotels.find(x => x.hotel_id === hotelSelect.value);
  hotelSubtitle.textContent = h ? `${h.hotel_id} · ${h.city}` : "";
}

async function loadPlan(hotelId) {
  updateSubtitle();
  activeFilter = null;
  runStatus.textContent = "Loading...";
  const resp = await fetch(`/api/hotels/${hotelId}/plan`);
  currentPlan = await resp.json();
  buildPerkLabels();
  runStatus.textContent = "";
  render();
}

async function runPlan(hotelId) {
  runStatus.textContent = "Running weekly plan...";
  runBtn.disabled = true;
  const t0 = performance.now();
  const resp = await fetch(`/api/hotels/${hotelId}/run`, { method: "POST" });
  currentPlan = await resp.json();
  buildPerkLabels();
  const elapsed = ((performance.now() - t0) / 1000).toFixed(2);
  runStatus.textContent = `Done in ${elapsed}s (${Object.keys(currentPlan.rows).length} bookings)`;
  runBtn.disabled = false;
  activeFilter = null;
  render();
}

function buildPerkLabels() {
  perkLabels = {};
  for (const row of Object.values(currentPlan.rows)) {
    for (const p of row.eligible) perkLabels[p.perk] = p.short_name || titleCase(p.perk);
  }
}

function perkLabel(perkId) {
  return perkLabels[perkId] || titleCase(perkId);
}

function expectedProfitFor(row) {
  const d = row.decision;
  if (!d || !d.perk) return null;
  if (d.expected_profit !== undefined && d.expected_profit !== null) return d.expected_profit;
  const perkEntry = row.eligible.find(p => p.perk === d.perk);
  const likelihood = row.likelihoods[d.perk];
  if (perkEntry && likelihood !== undefined) return Math.round((perkEntry.price - perkEntry.cost) * likelihood * 100) / 100;
  return null;
}

function render() {
  if (!currentPlan) return;
  renderSummary();
  renderFilterBar();
  renderTable();
}

function renderSummary() {
  const s = currentPlan.summary;
  const tiles = Object.entries(s).map(([k, v]) => {
    const label = TILE_LABELS[k] || perkLabel(k);
    const isActive = activeFilter === k;
    return `<button class="tile ${isActive ? "active" : ""}" data-filter="${k}">
      <div class="n">${v}</div><div class="label">${label}</div>
    </button>`;
  }).join("");
  summaryEl.innerHTML = tiles;
  summaryEl.querySelectorAll("[data-filter]").forEach(el => {
    el.addEventListener("click", () => {
      activeFilter = activeFilter === el.dataset.filter ? null : el.dataset.filter;
      render();
    });
  });
}

function renderFilterBar() {
  if (!activeFilter) { activeFilterEl.textContent = ""; return; }
  const label = TILE_LABELS[activeFilter] || perkLabel(activeFilter);
  activeFilterEl.innerHTML = `Showing: <strong>${label}</strong><span class="clear-filter" id="clear-filter">clear</span>`;
  document.getElementById("clear-filter").onclick = () => { activeFilter = null; render(); };
}

function rowMatchesFilter(row) {
  if (!activeFilter) return true;
  if (activeFilter === "flagged") return row.flags.length > 0;
  if (activeFilter === "unreachable") return row.status === "unreachable";
  if (activeFilter === "no_offer") return row.decision && row.decision.source === "no_offer";
  return row.decision && row.decision.perk === activeFilter;
}

function renderTable() {
  const rows = Object.values(currentPlan.rows).sort((a, b) => a.booking_id.localeCompare(b.booking_id));
  const visible = rows.filter(rowMatchesFilter);
  rowCountEl.textContent = `${visible.length} of ${rows.length} bookings`;
  bodyEl.innerHTML = visible.map(renderRow).join("");
  bodyEl.querySelectorAll("[data-open]").forEach(el => {
    el.addEventListener("click", () => openDetail(el.dataset.open));
  });
}

function statusPill(status) {
  return `<span class="pill status-${status}">${status.replace(/_/g, " ")}</span>`;
}

function renderRow(row) {
  const decision = row.decision;
  let perkCell = "&mdash;";
  let priceCell = "";
  let profitCell = "";
  let statusCell = statusPill("unreachable");

  if (row.status !== "unreachable" && decision) {
    if (decision.source === "no_offer") {
      perkCell = "No offer";
      statusCell = statusPill("no_offer");
    } else {
      const perkEntry = row.eligible.find(p => p.perk === decision.perk) || {};
      perkCell = perkLabel(decision.perk) + (decision.source === "segment_default" ? ' <span class="muted">(default)</span>' : "");
      priceCell = perkEntry.price ? `$${perkEntry.price}` : "";
      const expected = expectedProfitFor(row);
      profitCell = expected !== null ? `$${expected}` : "";
      statusCell = statusPill(row.acceptance ? row.acceptance.status : "offered");
    }
  }

  const occasionBadge = row.profile.occasion_tag ? `<div class="sub">${OCCASION_LABELS[row.profile.occasion_tag]}</div>` : "";

  return `
    <tr class="${row.flags.length ? "flagged" : ""}">
      <td><button class="booking-link" data-open="${row.booking_id}">${row.booking_id}</button></td>
      <td class="guest-cell">
        <div class="segment">${segmentLabel(row.profile.segment)}</div>
        <div class="sub">${row.profile.nights} night${row.profile.nights === 1 ? "" : "s"}</div>
        ${occasionBadge}
      </td>
      <td>${perkCell}</td>
      <td>${priceCell}</td>
      <td>${profitCell}</td>
      <td>${statusCell}</td>
      <td>${row.flags.map(f => `<span class="pill flag">${titleCase(f)}</span>`).join("")}</td>
    </tr>
  `;
}

// ---------- Detail modal ----------

function closeDetail() {
  detailPanel.classList.add("hidden");
  detailBody.innerHTML = "";
}

function openDetail(bookingId) {
  renderDetail(bookingId);
  detailPanel.classList.remove("hidden");
}

function compareTableRows(row) {
  const decision = row.decision;
  const sorted = [...row.eligible].sort((a, b) => {
    const eA = expectedProfitForPerk(row, a.perk) ?? -1;
    const eB = expectedProfitForPerk(row, b.perk) ?? -1;
    return eB - eA;
  });
  return sorted.map(p => {
    const profit = p.price - p.cost;
    const likelihood = row.likelihoods[p.perk];
    const expected = likelihood !== undefined ? Math.round(profit * likelihood * 100) / 100 : null;
    const isChosen = decision && decision.perk === p.perk;
    const statusNote = p.status === "request_only" ? "request-only" : (p.open === false ? "full" : "");
    return `
      <tr class="${isChosen ? "chosen" : ""}">
        <td>${p.short_name}${isChosen ? " ★" : ""}</td>
        <td>$${p.price}</td>
        <td>$${p.cost}</td>
        <td>$${profit}</td>
        <td>${likelihood !== undefined ? likelihood.toFixed(2) : "—"}</td>
        <td>${expected !== null ? "$" + expected : "—"}</td>
        <td class="status-note">${statusNote}
          ${!isChosen ? `<button class="small" data-use-perk="${p.perk}" data-booking="${row.booking_id}">Use this</button>` : ""}
        </td>
      </tr>
    `;
  }).join("");
}

function expectedProfitForPerk(row, perkId) {
  const p = row.eligible.find(e => e.perk === perkId);
  const l = row.likelihoods[perkId];
  if (!p || l === undefined) return null;
  return (p.price - p.cost) * l;
}

function renderDetail(bookingId) {
  const row = currentPlan.rows[bookingId];
  const profile = row.profile;
  const decision = row.decision;

  const badges = [];
  if (profile.occasion_tag) badges.push(`<span class="badge occasion">${OCCASION_LABELS[profile.occasion_tag]}</span>`);
  if (profile.vip) badges.push(`<span class="badge vip">VIP</span>`);
  if (profile.returning) badges.push(`<span class="badge returning">Returning guest</span>`);
  row.flags.forEach(f => badges.push(`<span class="badge flag">${titleCase(f)}</span>`));

  const checklistLine = profile.checklist
    ? `Checklist: ${profile.checklist.interests && profile.checklist.interests.length ? "interested in " + profile.checklist.interests.join(", ") : "no stated interests"}${profile.checklist.celebrating === "yes" ? ", celebrating" : ""}`
    : "Checklist: skipped";

  const removedHtml = row.removed.length
    ? row.removed.map(r => `<div class="item">${perkLabel(r.perk)} — removed (${r.rule}): ${r.why}</div>`).join("")
    : `<div class="item">Nothing removed — every catalog perk was eligible.</div>`;

  let bodyHtml = `
    <div class="detail-header">
      <div>
        <h2>${bookingId}</h2>
        <div class="muted">${segmentLabel(profile.segment)} · arrives ${profile.arrival} · ${profile.nights} night${profile.nights === 1 ? "" : "s"} · booked ${profile.lead_days}d ahead</div>
      </div>
    </div>
    <div class="badge-row">${badges.join("") || '<span class="muted">No special flags</span>'}</div>
    <div class="muted" style="margin-bottom:14px">${checklistLine}</div>
  `;

  if (row.status === "unreachable") {
    bodyHtml += `<div class="reason-box">This booking has no reachable email and was skipped (logged as unreachable).</div>`;
  } else {
    bodyHtml += `<div class="reason-box">${decision.reason || "No reason recorded."}</div>`;
    bodyHtml += `
      <div class="section-title">Profit comparison across eligible perks</div>
      <table class="compare-table">
        <thead><tr><th>Perk</th><th>Price</th><th>Cost</th><th>Profit</th><th>Likelihood</th><th>Expected profit</th><th></th></tr></thead>
        <tbody>${compareTableRows(row)}</tbody>
      </table>
      <div class="section-title">Removed perks</div>
      <div class="removed-list">${removedHtml}</div>
      <div class="actions-row" id="detail-actions"></div>
      <div id="email-area"></div>
      <div id="narration-area" class="narration-area"></div>
    `;
  }

  detailBody.innerHTML = bodyHtml;
  if (row.status !== "unreachable") {
    renderActions(row);
    bindCompareUseButtons(row);
  }
}

function bindCompareUseButtons(row) {
  detailBody.querySelectorAll("[data-use-perk]").forEach(btn => {
    btn.addEventListener("click", async () => {
      const hotelId = hotelSelect.value;
      const perk = btn.dataset.usePerk;
      const updated = await (await fetch(`/api/hotels/${hotelId}/bookings/${row.booking_id}/review`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ approved: true, override_perk: perk }),
      })).json();
      currentPlan.rows[row.booking_id] = updated;
      render();
      renderDetail(row.booking_id);
    });
  });
}

function renderActions(row) {
  const actionsEl = document.getElementById("detail-actions");
  const hotelId = hotelSelect.value;
  const buttons = [];

  buttons.push(`<button class="small primary" id="act-approve">Approve</button>`);

  if (!row.acceptance) {
    buttons.push(`<button class="small" id="act-accept">Simulate guest accepts</button>`);
  } else if (row.acceptance.status === "request_pending") {
    buttons.push(`<button class="small primary" id="act-staff-confirm">Staff confirms</button>`);
    buttons.push(`<button class="small danger" id="act-staff-expire">Let request expire</button>`);
  } else {
    buttons.push(`<span class="muted">${row.acceptance.guest_message || ""}</span>`);
  }

  buttons.push(`<button class="small" id="act-send-email">Preview / send email</button>`);
  buttons.push(`<button class="small" id="act-narrate">Narrate (agent walkthrough)</button>`);

  actionsEl.innerHTML = buttons.join(" ");

  document.getElementById("act-approve").onclick = async () => {
    const updated = await (await fetch(`/api/hotels/${hotelId}/bookings/${row.booking_id}/review`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ approved: true, override_perk: null }),
    })).json();
    currentPlan.rows[row.booking_id] = updated;
    render();
  };

  const acceptBtn = document.getElementById("act-accept");
  if (acceptBtn) acceptBtn.onclick = async () => {
    const updated = await (await fetch(`/api/hotels/${hotelId}/bookings/${row.booking_id}/accept`, { method: "POST" })).json();
    currentPlan.rows[row.booking_id] = updated;
    render();
    renderDetail(row.booking_id);
  };

  const confirmBtn = document.getElementById("act-staff-confirm");
  if (confirmBtn) confirmBtn.onclick = () => resolveStaff(row.booking_id, true);
  const expireBtn = document.getElementById("act-staff-expire");
  if (expireBtn) expireBtn.onclick = () => resolveStaff(row.booking_id, false);

  document.getElementById("act-send-email").onclick = () => sendEmail(hotelId, row.booking_id);
  document.getElementById("act-narrate").onclick = () => narrate(hotelId, row.booking_id);
}

async function resolveStaff(bookingId, confirmed) {
  const hotelId = hotelSelect.value;
  const updated = await (await fetch(`/api/hotels/${hotelId}/bookings/${bookingId}/staff-confirm`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ confirmed }),
  })).json();
  currentPlan.rows[bookingId] = updated;
  render();
  renderDetail(bookingId);
}

async function sendEmail(hotelId, bookingId) {
  const area = document.getElementById("email-area");
  area.innerHTML = `<div class="spinner">Filling template...</div>`;
  const updated = await (await fetch(`/api/hotels/${hotelId}/bookings/${bookingId}/send-email`, { method: "POST" })).json();
  currentPlan.rows[bookingId] = updated;
  const email = updated.email;
  if (email.error) {
    area.innerHTML = `<div class="email-preview">${email.error}</div>`;
    return;
  }
  area.innerHTML = `
    <div class="email-preview">
      <strong>Sent:</strong> ${email.body}
      ${email.urgency_flags.length ? `<div class="urgency-warning">⚠ Template flagged for review: contains "${email.urgency_flags.join(", ")}" (R-UX-04)</div>` : ""}
    </div>
  `;
}

async function narrate(hotelId, bookingId) {
  const area = document.getElementById("narration-area");
  area.innerHTML = `<div class="section-title">Agent walkthrough</div><div class="spinner">Calling the coordinator agent (can take 10-30s on a free model)...</div>`;
  try {
    const resp = await fetch(`/api/hotels/${hotelId}/bookings/${bookingId}/narrate`);
    const data = await resp.json();
    area.innerHTML = `<div class="section-title">Agent walkthrough</div>` +
      data.narration.map(line => `<div class="narration-line">${line}</div>`).join("");
  } catch (err) {
    area.innerHTML = `<div class="section-title">Agent walkthrough</div><div class="narration-line">Narration failed: ${err}</div>`;
  }
}

hotelSelect.addEventListener("change", () => loadPlan(hotelSelect.value));
runBtn.addEventListener("click", () => runPlan(hotelSelect.value));

loadHotels();
