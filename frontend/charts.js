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

// One line icon per perk (Lucide-style, 24px grid), tinted with the perk's
// category color. Purely decorative: the perk name is always shown beside it.
const PERK_ICON_PATHS = {
  spa_60: '<path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z"/><path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/>',
  couples_massage: '<path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/>',
  upgrade: '<path d="M2 21v-7a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v7"/><path d="M2 18h20"/><path d="M12 9V2"/><path d="m9 5 3-3 3 3"/>',
  late_checkout: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
  early_checkin: '<path d="M12 2v8"/><path d="m4.93 10.93 1.41 1.41"/><path d="M2 18h2"/><path d="M20 18h2"/><path d="m19.07 10.93-1.41 1.41"/><path d="M22 22H2"/><path d="m8 6 4-4 4 4"/><path d="M16 18a4 4 0 0 0-8 0"/>',
  dinner_for_two: '<path d="M3 2v7c0 1.1.9 2 2 2h4a2 2 0 0 0 2-2V2"/><path d="M7 2v20"/><path d="M21 15V2a5 5 0 0 0-5 5v6c0 1.1.9 2 2 2h3Zm0 0v7"/>',
  breakfast_for_two: '<path d="M10 2v2"/><path d="M14 2v2"/><path d="M6 2v2"/><path d="M16 8a1 1 0 0 1 1 1v8a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4V9a1 1 0 0 1 1-1h14a4 4 0 1 1 0 8h-1"/>',
  bottle_of_wine: '<path d="M8 22h8"/><path d="M7 10h10"/><path d="M12 15v7"/><path d="M12 15a5 5 0 0 0 5-5c0-2-.5-4-2-8H9c-1.5 4-2 6-2 8a5 5 0 0 0 5 5Z"/>',
  celebration_package: '<path d="M5.8 11.3 2 22l10.7-3.79"/><path d="M4 3h.01"/><path d="M22 8h.01"/><path d="M15 2h.01"/><path d="M22 20h.01"/><path d="m22 2-2.24.75a2.9 2.9 0 0 0-1.96 3.12c.1.86-.57 1.63-1.45 1.63h-.38c-.86 0-1.6.6-1.76 1.44L14 10"/><path d="M11 13c1.93 1.93 2.83 4.17 2 5-.83.83-3.07-.07-5-2-1.93-1.93-2.83-4.17-2-5 .83-.83 3.07.07 5 2Z"/>',
  parking: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 17V7h4a3 3 0 0 1 0 6H9"/>',
  airport_transfer: '<path d="M17.8 19.2 16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H4l-1 1 3 2 2 3 1-1v-3l3-2 3.5 5.3c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2z"/>',
  bike_rental: '<circle cx="18.5" cy="17.5" r="3.5"/><circle cx="5.5" cy="17.5" r="3.5"/><circle cx="15" cy="5" r="1"/><path d="M12 17.5V14l-3-3 4-3 2 3h2"/>',
  kids_welcome_kit: '<path d="M9 12h.01"/><path d="M15 12h.01"/><path d="M10 16c.5.3 1.2.5 2 .5s1.5-.2 2-.5"/><path d="M19 6.3a9 9 0 0 1 1.8 3.9 2 2 0 0 1 0 3.6 9 9 0 0 1-17.6 0 2 2 0 0 1 0-3.6A9 9 0 0 1 12 3c2 0 3.5 1.1 3.5 2.5s-.9 2.5-2 2.5c-.8 0-1.5-.4-1.5-1"/>',
  pet_package: '<circle cx="11" cy="4" r="2"/><circle cx="18" cy="8" r="2"/><circle cx="20" cy="16" r="2"/><path d="M9 10a5 5 0 0 1 5 5v3.5a3.5 3.5 0 0 1-6.84 1.045Q6.52 17.48 4.46 16.84A3.5 3.5 0 0 1 5.5 10Z"/>',
  wifi_premium: '<path d="M12 20h.01"/><path d="M2 8.82a15 15 0 0 1 20 0"/><path d="M5 12.86a10 10 0 0 1 14 0"/><path d="M8.5 16.43a5 5 0 0 1 7 0"/>',
};
const PERK_ICON_FALLBACK = '<path d="M12 3l1.9 5.8L20 10.5l-6.1 1.7L12 18l-1.9-5.8L4 10.5l6.1-1.7z"/>';
function perkIcon(perk) {
  return `<span class="perk-icon" style="--pc:${perkColor(perk)}" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${PERK_ICON_PATHS[perk] || PERK_ICON_FALLBACK}</svg></span>`;
}

function perkSort(a, b) {
  const ia = PERK_ORDER.indexOf(a), ib = PERK_ORDER.indexOf(b);
  return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
}

// Where each booking ended up. Status colors carry state, always with a label.
const OUTCOME_ORDER = ["confirmed", "pending", "sent", "ready", "held", "declined", "sold_out", "expired", "refunded", "no_offer"];
const OUTCOME_META = {
  confirmed: { label: "Confirmed", color: "var(--good)", fail: false },
  pending: { label: "Staff to confirm", color: "var(--s7)", fail: false },
  sent: { label: "Awaiting guest", color: "var(--brand)", fail: false },
  ready: { label: "Ready to send", color: "var(--s1)", fail: false },
  held: { label: "Held for review", color: "var(--warning)", fail: false },
  declined: { label: "Declined", color: "var(--serious)", fail: true },
  sold_out: { label: "Sold out at click", color: "var(--critical)", fail: true },
  expired: { label: "Request expired", color: "var(--critical)", fail: true },
  refunded: { label: "Refunded by staff", color: "var(--serious)", fail: true },
  no_offer: { label: "No offer", color: "var(--ink-3)", fail: true },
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

// ---------- Line chart ----------
// labels: x labels; series: [{name, color, values:[number|null]}];
// refs: [{name, value, color}] flat reference lines, named at the right end.
// Hover anywhere in a column: crosshair + tooltip with every series there.
function lineChart(labels, series, opts = {}) {
  const id = "c" + (++chartSeq);
  chartRegistry.set(id, w => lineChartSVG(labels, series, { ...opts, width: w }));
  return `<div class="chart-slot" data-chart="${id}"></div>`;
}

function lineChartSVG(labels, series, { height = 230, width = 640, fmt = num, refs = [], zero = false } = {}) {
  const W = width, H = height, padL = 44, padR = refs.length ? 112 : 56, padT = 18, padB = 30;
  const vals = [...series.flatMap(s => s.values.filter(v => v !== null && v !== undefined)), ...refs.map(r => r.value)];
  let lo = zero ? 0 : Math.min(...vals), hi = Math.max(...vals);
  const { step } = niceMax(Math.max(hi - lo, 1e-6), 4);
  lo = Math.floor(lo / step) * step;
  hi = Math.ceil(hi / step) * step;
  if (hi === lo) hi = lo + step;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const x = i => padL + (labels.length === 1 ? plotW / 2 : (i / (labels.length - 1)) * plotW);
  const y = v => padT + plotH - ((v - lo) / (hi - lo)) * plotH;

  let grid = "";
  for (let v = lo; v <= hi + 1e-9; v += step) {
    grid += `<line class="${v === lo ? "baseline" : "grid-line"}" x1="${padL}" x2="${W - padR}" y1="${y(v)}" y2="${y(v)}"/>`;
    grid += `<text class="tick" x="${padL - 8}" y="${y(v) + 4}" text-anchor="end">${fmt(v)}</text>`;
  }
  const every = Math.ceil(labels.length / Math.max(1, Math.floor(plotW / 46)));
  labels.forEach((l, i) => {
    const lastI = labels.length - 1;
    if ((i % every === 0 && lastI - i >= every) || i === lastI)
      grid += `<text class="tick" x="${x(i)}" y="${H - 8}" text-anchor="middle">${esc(l)}</text>`;
  });

  let marks = "";
  refs.forEach(r => {
    marks += `<line x1="${padL}" x2="${W - padR}" y1="${y(r.value)}" y2="${y(r.value)}" stroke="${r.color}" stroke-width="1.5" stroke-dasharray="5 4"/>
      <text class="label" x="${W - padR + 6}" y="${y(r.value) + 4}">${esc(r.name)}</text>`;
  });
  series.forEach(s => {
    let d = "", pen = false;
    s.values.forEach((v, i) => {
      if (v === null || v === undefined) { pen = false; return; }
      d += `${pen ? "L" : "M"}${x(i)},${y(v)}`;
      pen = true;
    });
    marks += `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>`;
    s.values.forEach((v, i) => {
      if (v === null || v === undefined) return;
      marks += `<circle cx="${x(i)}" cy="${y(v)}" r="4" fill="${s.color}" stroke="var(--surface, #fff)" stroke-width="2"/>`;
    });
    const last = s.values.length - 1 - [...s.values].reverse().findIndex(v => v !== null && v !== undefined);
    if (!refs.length) marks += `<text class="value" x="${x(last) + 9}" y="${y(s.values[last]) + 4}">${fmt(s.values[last])}</text>`;
  });

  let hits = "";
  const band = labels.length > 1 ? plotW / (labels.length - 1) : plotW;
  labels.forEach((l, i) => {
    const rows = [...series.filter(s => s.values[i] !== null && s.values[i] !== undefined).map(s => [s.color, s.name, fmt(s.values[i])]),
      ...refs.map(r => [r.color, r.name, fmt(r.value)])];
    hits += `<g class="xmark" ${tipAttr(tipHTML(l, rows))}>
      <rect x="${x(i) - band / 2}" y="${padT}" width="${band}" height="${plotH}" fill="transparent"/>
      <line class="xhair" x1="${x(i)}" x2="${x(i)}" y1="${padT}" y2="${padT + plotH}"/></g>`;
  });

  const legend = series.length > 1
    ? `<div class="legend">${series.map(s => `<span><i style="background:${s.color}"></i>${esc(s.name)}</span>`).join("")}</div>` : "";
  return `<div class="chart"><svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img">${grid}${marks}${hits}</svg></div>${legend}`;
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
