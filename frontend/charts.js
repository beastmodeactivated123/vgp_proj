// Small, dependency-free chart kit (SVG + HTML). Every chart ships a hover
// tooltip, a legend when it has 2+ series, and a table view via the card.

const PERK_ORDER = ["spa_60", "couples_massage", "upgrade", "late_checkout", "early_checkin", "dinner_for_two",
  "breakfast_for_two", "bottle_of_wine", "celebration_package", "parking", "airport_transfer", "bike_rental",
  "kids_welcome_kit", "pet_package", "wifi_premium"];
const PERK_NAMES = {
  spa_60: "Spa", couples_massage: "Couples massage", upgrade: "Room upgrade", late_checkout: "Late checkout",
  early_checkin: "Early check-in", dinner_for_two: "Dinner for two", breakfast_for_two: "Breakfast for two",
  bottle_of_wine: "Bottle of wine", celebration_package: "Celebration package", parking: "Parking",
  airport_transfer: "Airport transfer", bike_rental: "Bike rental", kids_welcome_kit: "Kids' kit",
  pet_package: "Pet package", wifi_premium: "Premium Wi-Fi",
};
// 15 perks is more than a colorblind-safe palette can tell apart, so color
// follows the perk's CATEGORY (fixed, never by rank) and names carry identity.
const PERK_CATEGORY = {
  spa_60: "wellness", couples_massage: "wellness",
  upgrade: "room", late_checkout: "room", early_checkin: "room",
  dinner_for_two: "dining", breakfast_for_two: "dining", bottle_of_wine: "dining", celebration_package: "dining",
  parking: "travel", airport_transfer: "travel", bike_rental: "travel",
  kids_welcome_kit: "family", pet_package: "family",
  wifi_premium: "connectivity",
};
const CATEGORY_META = {
  wellness: { name: "Wellness", color: "var(--s1)" },
  room: { name: "Room & timing", color: "var(--s2)" },
  dining: { name: "Food & drink", color: "var(--s3)" },
  travel: { name: "Getting around", color: "var(--s4)" },
  family: { name: "Kids & pets", color: "var(--s5)" },
  connectivity: { name: "Connectivity", color: "var(--s7)" },
};
const CATEGORY_ORDER = Object.keys(CATEGORY_META);
function perkCategory(perk) { return PERK_CATEGORY[perk] || "connectivity"; }
function perkColor(perk) { return CATEGORY_META[perkCategory(perk)].color; }
function perkName(perk) { return PERK_NAMES[perk] || titleCase(perk); }
function perkSort(a, b) {
  const ia = PERK_ORDER.indexOf(a), ib = PERK_ORDER.indexOf(b);
  return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
}

// Where each booking ended up. Status colors carry state, always with a label.
const OUTCOME_ORDER = ["confirmed", "pending", "sent", "ready", "held", "declined", "sold_out", "expired", "no_offer", "unreachable"];
const OUTCOME_META = {
  confirmed: { label: "Confirmed", color: "var(--good)", fail: false },
  pending: { label: "Staff to confirm", color: "var(--s7)", fail: false },
  sent: { label: "Awaiting guest", color: "var(--brand)", fail: false },
  ready: { label: "Ready to send", color: "var(--s1)", fail: false },
  held: { label: "Held for review", color: "var(--warning)", fail: false },
  declined: { label: "Declined", color: "var(--serious)", fail: true },
  sold_out: { label: "Sold out at click", color: "var(--critical)", fail: true },
  expired: { label: "Request expired", color: "var(--critical)", fail: true },
  no_offer: { label: "No offer", color: "var(--ink-3)", fail: true },
  unreachable: { label: "Unreachable", color: "var(--axis)", fail: true },
};
function outcomePill(outcome) {
  const m = OUTCOME_META[outcome] || { label: outcome, color: "var(--ink-3)" };
  return `<span class="opill"><i style="background:${m.color}"></i>${esc(m.label)}</span>`;
}

const PARTY_ORDER = ["couple", "family", "solo", "group", "business"];
const PARTY_NAMES = { couple: "Couples", family: "Families", solo: "Solo", group: "Groups", business: "Business" };
const PARTY_COLORS = { couple: "var(--s1)", family: "var(--s2)", solo: "var(--s3)", group: "var(--s4)", business: "var(--s7)" };

function titleCase(s) { return String(s).replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase()); }
function esc(s) {
  return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
function money(n, dp = 0) {
  if (n === null || n === undefined) return "—";
  return "$" + Number(n).toLocaleString(undefined, { minimumFractionDigits: dp, maximumFractionDigits: dp });
}
function pct(n, dp = 0) { return n === null || n === undefined ? "—" : (n * 100).toFixed(dp) + "%"; }
function num(n) { return Number(n).toLocaleString(); }

// Tooltip body: title + rows of [color, label, value]
function tipHTML(title, rows = []) {
  return `<div class="t">${esc(title)}</div>` + rows.map(([c, l, v]) =>
    `<div class="l">${c ? `<i style="background:${c}"></i>` : ""}${esc(l)}<b>${esc(v)}</b></div>`).join("");
}
function tipAttr(html) { return `data-tip="${esc(html)}"`; }

function niceMax(v, ticks = 4) {
  if (v <= 0) return { max: ticks, step: 1 };
  const raw = v / ticks;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= raw);
  return { max: step * Math.ceil(v / step), step };
}

function roundedTop(x, y, w, h, r) {
  if (h <= 0) return "";
  r = Math.min(r, h, w / 2);
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
}

// ---------- Stacked / single columns ----------
// data: [{x, xSub?, [key]: n}], keys: [{key, name, color}]
// Column charts are drawn at the card's real pixel width (not scaled), so text
// stays the same size on any screen. The slot is filled by hydrateCharts().
const chartRegistry = new Map();
let chartSeq = 0;
function columnChart(data, keys, opts = {}) {
  const id = "c" + (++chartSeq);
  chartRegistry.set(id, w => columnChartSVG(data, keys, { ...opts, width: w }));
  return `<div class="chart-slot" data-chart="${id}"></div>`;
}
function hydrateCharts(root = document) {
  root.querySelectorAll(".chart-slot[data-chart]").forEach(slot => {
    const build = chartRegistry.get(slot.dataset.chart);
    const w = Math.round(slot.clientWidth);
    if (!build || w === 0 || Number(slot.dataset.w) === w) return;
    slot.dataset.w = w;
    slot.innerHTML = build(w);
  });
}
let resizeTimer = null;
window.addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => hydrateCharts(), 120); });

function columnChartSVG(data, keys, { height = 240, width = 640, fmt = num, labelTotals = true } = {}) {
  const W = width, H = height, padL = 34, padR = 8, padT = 22, padB = 40;
  const totals = data.map(d => keys.reduce((s, k) => s + (d[k.key] || 0), 0));
  const { max, step } = niceMax(Math.max(...totals, 1));
  const plotH = H - padT - padB, plotW = W - padL - padR;
  const band = plotW / data.length;
  const bw = Math.min(26, band * 0.5);
  const y = v => padT + plotH - (v / max) * plotH;

  let grid = "";
  for (let v = 0; v <= max + 1e-9; v += step) {
    grid += `<line class="${v === 0 ? "baseline" : "grid-line"}" x1="${padL}" x2="${W - padR}" y1="${y(v)}" y2="${y(v)}"/>`;
    grid += `<text class="tick" x="${padL - 8}" y="${y(v) + 4}" text-anchor="end">${fmt(v)}</text>`;
  }

  let cols = "";
  data.forEach((d, i) => {
    const cx = padL + band * i + band / 2;
    const x = cx - bw / 2;
    let acc = 0;
    const present = keys.filter(k => (d[k.key] || 0) > 0);
    let segs = "";
    present.forEach((k, j) => {
      const v = d[k.key];
      const y0 = y(acc), y1 = y(acc + v);
      const gap = j > 0 ? 2 : 0;
      const h = Math.max(0, y0 - y1 - gap);
      const top = j === present.length - 1;
      segs += top
        ? `<path d="${roundedTop(x, y1, bw, h, 4)}" fill="${k.color}"/>`
        : `<rect x="${x}" y="${y1}" width="${bw}" height="${h}" fill="${k.color}"/>`;
      acc += v;
    });
    const tip = tipHTML(`${d.x}${d.xSub ? " · " + d.xSub : ""}`,
      [...keys.filter(k => d[k.key]).map(k => [k.color, k.name, fmt(d[k.key])]), ...(keys.length > 1 ? [["", "Total", fmt(totals[i])]] : [])]);
    cols += `<g class="mark" ${tipAttr(tip)}>
      <rect x="${padL + band * i}" y="${padT}" width="${band}" height="${plotH}" fill="transparent"/>
      <g class="grow-y" style="animation-delay:${i * 50}ms">${segs}</g>
      ${labelTotals && totals[i] ? `<text class="value" x="${cx}" y="${y(totals[i]) - 7}" text-anchor="middle">${fmt(totals[i])}</text>` : ""}
      <text class="label" x="${cx}" y="${H - padB + 18}" text-anchor="middle">${esc(d.x)}</text>
      ${d.xSub ? `<text class="tick" x="${cx}" y="${H - padB + 32}" text-anchor="middle">${esc(d.xSub)}</text>` : ""}
    </g>`;
  });

  const legend = keys.length > 1
    ? `<div class="legend">${keys.map(k => `<span><i style="background:${k.color}"></i>${esc(k.name)}</span>`).join("")}</div>` : "";
  return `<div class="chart hoverable"><svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img">${grid}${cols}</svg></div>${legend}`;
}

// ---------- Horizontal bars (HTML) ----------
// items: [{label, value, color, valueLabel?, tip?, sub?}]
function hBars(items, { max, fmt = num } = {}) {
  const m = max ?? Math.max(...items.map(i => i.value), 1);
  return `<div class="chart hbars">${items.map((it, i) => `
    <div class="hbar mark" ${tipAttr(it.tip || tipHTML(it.label, [[it.color, it.sub || "Value", it.valueLabel ?? fmt(it.value)]]))}>
      <div class="hbar-label"><i style="background:${it.color}"></i><span>${esc(it.label)}</span></div>
      <div class="hbar-track"><b class="grow-x" style="width:${Math.max(0.5, (it.value / m) * 100)}%;background:${it.color};animation-delay:${i * 50}ms"></b></div>
      <div class="hbar-val">${esc(it.valueLabel ?? fmt(it.value))}</div>
    </div>`).join("")}</div>`;
}

// ---------- Donut ----------
// items: [{label, value, color}]
function donut(items, centerValue, centerLabel) {
  const total = items.reduce((s, i) => s + i.value, 0) || 1;
  const R = 70, C = 2 * Math.PI * R, GAP = 3;
  let offset = 0;
  const arcs = items.filter(i => i.value > 0).map((it, idx) => {
    const len = (it.value / total) * C;
    const dash = Math.max(0, len - GAP);
    const arc = `<circle class="mark donut-arc" cx="90" cy="90" r="${R}" fill="none" stroke="${it.color}" stroke-width="22"
      stroke-dasharray="${dash} ${C - dash}" stroke-dashoffset="${-offset}" transform="rotate(-90 90 90)"
      style="animation: donut-in .9s ${idx * 80}ms cubic-bezier(.2,.8,.2,1) both"
      ${tipAttr(tipHTML(it.label, [[it.color, "Bookings", num(it.value)], ["", "Share", pct(it.value / total)]]))}/>`;
    offset += len;
    return arc;
  }).join("");
  const list = items.map(it => `<div class="row"><i style="background:${it.color}"></i><span class="name">${esc(it.label)}</span>
    <span class="n">${num(it.value)}</span><span class="pct">${pct(it.value / total)}</span></div>`).join("");
  return `<div class="donut-wrap">
    <div class="chart"><svg viewBox="0 0 180 180"><circle cx="90" cy="90" r="${R}" fill="none" stroke="var(--hairline)" stroke-width="22"/>${arcs}</svg>
      <div class="donut-center"><div><b>${esc(centerValue)}</b><span>${esc(centerLabel)}</span></div></div></div>
    <div class="donut-list">${list}</div></div>`;
}

// ---------- Segmented bar (one whole split into parts) ----------
function segBar(items, { tall = false, fmt = num } = {}) {
  const total = items.reduce((s, i) => s + i.value, 0) || 1;
  const parts = items.filter(i => i.value > 0).map((it, idx) => {
    const share = it.value / total;
    const label = tall && share > 0.09 ? pct(share) : "";
    return `<i class="mark" style="flex:${it.value} 1 0;background:${it.color};animation-delay:${idx * 60}ms"
      ${tipAttr(tipHTML(it.label, [[it.color, "Value", fmt(it.value)], ["", "Share", pct(share)]]))}>${label}</i>`;
  }).join("");
  const legend = items.map(it => `<span><i class="sw" style="background:${it.color}"></i>${esc(it.label)}</span>`).join("");
  return `<div class="segbar ${tall ? "tall" : ""}">${parts}</div><div class="seg-legend">${legend}</div>`;
}

function dataTable(headers, rows) {
  return `<table class="data-table"><thead><tr>${headers.map(h => `<th>${esc(h)}</th>`).join("")}</tr></thead>
    <tbody>${rows.map(r => `<tr>${r.map(c => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}

// ---------- Card ----------
function card({ span = 6, title, sub = "", tag = "", body, table = null, cls = "" }) {
  const toggle = table ? `<button class="table-toggle" data-table-toggle>Table</button>` : "";
  return `<div class="card span-${span} ${cls}">
    <div class="card-head"><div><h3 class="card-title">${esc(title)}</h3>${sub ? `<div class="card-sub">${sub}</div>` : ""}</div>
      <div class="spacer"></div>${tag ? `<span class="card-tag">${esc(tag)}</span>` : ""}${toggle}</div>
    <div class="card-body">${body}</div>
    ${table ? `<div class="card-table" hidden>${table}</div>` : ""}
  </div>`;
}

function lockedState(title, text) {
  return `<div class="locked"><div>
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>
    <b>${esc(title)}</b>${esc(text)}</div></div>`;
}

// ---------- Global interactions: tooltip, dimming, table toggles ----------
(function () {
  const tt = document.getElementById("tooltip");
  let hot = null;
  document.addEventListener("mouseover", e => {
    const el = e.target.closest("[data-tip]");
    if (el === hot) return;
    if (hot) { hot.classList.remove("hot"); hot.closest(".chart")?.classList.remove("dimming"); }
    hot = el;
    if (!el) { tt.classList.remove("show"); return; }
    tt.innerHTML = el.dataset.tip;
    tt.classList.add("show");
    if (el.classList.contains("mark")) { el.classList.add("hot"); el.closest(".chart")?.classList.add("dimming"); }
  });
  document.addEventListener("mousemove", e => {
    if (!hot) return;
    const pad = 14, r = tt.getBoundingClientRect();
    let x = e.clientX + pad, y = e.clientY + pad;
    if (x + r.width > innerWidth - 8) x = e.clientX - r.width - pad;
    if (y + r.height > innerHeight - 8) y = e.clientY - r.height - pad;
    tt.style.left = x + "px"; tt.style.top = y + "px";
  });
  document.addEventListener("click", e => {
    const btn = e.target.closest("[data-table-toggle]");
    if (!btn) return;
    const c = btn.closest(".card");
    const showTable = c.querySelector(".card-table").hidden;
    c.querySelector(".card-table").hidden = !showTable;
    c.querySelector(".card-body").hidden = showTable;
    btn.textContent = showTable ? "Chart" : "Table";
    hydrateCharts(c);
  });
})();
