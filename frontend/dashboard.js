// Overview page (this hotel only).

const dashboardCache = { overview: null };

const SOURCE_META = {
  likelihood_choice: { label: "Profit-ranked pick", color: "var(--brand)" },
  segment_default: { label: "Segment default", color: "var(--s3)" },
  specialist_override: { label: "Specialist override", color: "var(--s4)" },
  no_offer: { label: "No offer", color: "var(--ink-3)" },
};
const RULE_TEXT = {
  "R-OPS-01": "Full on a stay date",
  "R-OPS-02": "Below minimum price",
  "R-OPS-05": "Oversold too often",
  "R-OPS-06": "Doesn't fit the booking",
};

const ICONS = {
  users: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/></svg>`,
  mail: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="m22 7-10 6L2 7"/></svg>`,
  check: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>`,
  eye: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>`,
  bolt: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="m13 2-9 12h8l-1 8 9-12h-8z"/></svg>`,
  trend: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="m22 7-8.5 8.5-5-5L2 17"/><path d="M16 7h6v6"/></svg>`,
  shield: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></svg>`,
  layers: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m12 2 10 5-10 5L2 7z"/><path d="m2 17 10 5 10-5M2 12l10 5 10-5"/></svg>`,
  percent: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M19 5 5 19"/><circle cx="6.5" cy="6.5" r="2.5"/><circle cx="17.5" cy="17.5" r="2.5"/></svg>`,
};

function channelName(c) { return { "booking.com": "Booking.com", expedia: "Expedia" }[c] || titleCase(c); }

function fmtDate(d, opts = { month: "short", day: "numeric" }) {
  return new Date(d + "T12:00:00").toLocaleDateString(undefined, opts);
}

function statCard({ icon, tone, label, value, foot = "", meter = null, meterColor = "var(--brand)" }) {
  const m = meter !== null ? `<div class="meter"><i style="width:${Math.round(meter * 100)}%;background:${meterColor}"></i></div>` : "";
  return `<div class="card stat">
    <div class="stat-top"><div class="stat-icon ${tone}">${icon}</div><div class="stat-label">${esc(label)}</div></div>
    <div class="stat-value">${value}</div>
    <div class="stat-foot">${m}<span>${foot}</span></div>
  </div>`;
}

// =====================================================================
// OVERVIEW
// =====================================================================

async function loadOverview(hotelId, force) {
  const grid = document.getElementById("overview-grid");
  if (!force && dashboardCache.overview && dashboardCache.overview.hotel.hotel_id === hotelId) return;
  if (!dashboardCache.overview) grid.innerHTML = `<div class="card span-12"><div class="spinner">Loading overview…</div></div>`;
  const data = await (await fetch(`/api/hotels/${hotelId}/overview`)).json();
  if (hotelId !== hotelSelect.value) return; // user switched hotels mid-load
  const prev = dashboardCache.overview;
  dashboardCache.overview = data;
  overviewDirty = false;
  if (prev && prev.hotel.hotel_id === hotelId && JSON.stringify(prev) === JSON.stringify(data)) return;
  // Redraw in place: keep the scroll position and any cards switched to Table view.
  const tableTitles = [...grid.querySelectorAll(".card")]
    .filter(c => c.querySelector(".card-table") && !c.querySelector(".card-table").hidden)
    .map(c => c.querySelector(".card-title").textContent);
  const scrollY = window.scrollY;
  renderOverview(data);
  grid.querySelectorAll(".card").forEach(c => {
    if (tableTitles.includes(c.querySelector(".card-title")?.textContent)) c.querySelector("[data-table-toggle]")?.click();
  });
  window.scrollTo(0, scrollY);
}

// Keep the Overview live: whenever the plan changes (live run, staff confirm,
// guest answer), re-fetch it at most about once a second while it's on screen.
let overviewRefreshTimer = null;
function refreshOverviewSoon() {
  if (currentRoute() !== "overview" || overviewRefreshTimer) return;
  overviewRefreshTimer = setTimeout(async () => {
    try {
      if (currentRoute() === "overview") await loadOverview(hotelSelect.value, true);
    } finally {
      overviewRefreshTimer = null;
    }
  }, 800);
}

function renderOverview(d) {
  const k = d.kpis;
  const plan = d.plan;
  document.getElementById("week-label").textContent =
    d.hotel.week_start ? `${fmtDate(d.hotel.week_start)} – ${fmtDate(d.hotel.week_end)}` : "This week";

  const html = [
    heroCard(d),
    `<div class="span-6 stat-grid">
      ${statCard({ icon: ICONS.users, tone: "tone-brand", label: "Arrivals this week", value: num(k.arrivals),
        foot: `${num(k.room_nights)} room-nights · avg rate ${money(k.avg_rate)}` })}
      ${statCard({ icon: ICONS.mail, tone: "tone-blue", label: "Staff to confirm", value: num(plan ? plan.pending_count : 0),
        foot: plan && plan.pending_count
          ? `${money(plan.pending_profit)} not counted until staff confirm · <a href="#/plan" data-filter-link="o:pending" style="color:var(--brand-ink);font-weight:700;text-decoration:none">Confirm →</a>`
          : "Request-only perks the guest accepted" })}
      ${statCard({ icon: ICONS.check, tone: "tone-good", label: "Checklist answered", value: `${num(k.checklist_answered)}<small class="muted"> / ${num(k.arrivals)}</small>`,
        meter: k.checklist_answered / (k.arrivals || 1), meterColor: "var(--good)", foot: `${pct(k.checklist_answered / (k.arrivals || 1))} · optional (R-PRIV-03)` })}
      ${plan
        ? statCard({ icon: ICONS.eye, tone: "tone-warn", label: "Waiting for your review", value: num((plan.outcomes || {}).held || 0),
            foot: `${num(plan.flagged_bookings)} flagged in total · <a href="#/plan" style="color:var(--brand-ink);font-weight:700;text-decoration:none">Review →</a>` })
        : statCard({ icon: ICONS.eye, tone: "tone-warn", label: "Likely to need a human look", value: num(k.review_signals),
            foot: "Notes, VIP or returning guests" })}
    </div>`,

    plan ? profitBreakdownCard(plan) : "",

    card({
      span: 8, title: "Arrivals by day", sub: "Who's checking in each day, by party type",
      body: columnChart(
        d.arrivals_by_day.map(r => ({ ...r, x: r.weekday, xSub: fmtDate(r.date) })),
        PARTY_ORDER.map(p => ({ key: p, name: PARTY_NAMES[p], color: PARTY_COLORS[p] })),
      ),
      table: dataTable(["Date", ...PARTY_ORDER.map(p => PARTY_NAMES[p]), "Total"],
        d.arrivals_by_day.map(r => [`${r.weekday} ${fmtDate(r.date)}`, ...PARTY_ORDER.map(p => r[p]), PARTY_ORDER.reduce((s, p) => s + r[p], 0)])),
    }),
    card({
      span: 4, title: "Guest mix", sub: "Party type from booking details only (R-ETH-04)",
      body: donut(PARTY_ORDER.map(p => ({ label: PARTY_NAMES[p], value: d.party_mix[p] || 0, color: PARTY_COLORS[p] })), num(k.arrivals), "guests"),
      table: dataTable(["Party", "Bookings"], PARTY_ORDER.map(p => [PARTY_NAMES[p], d.party_mix[p] || 0])),
    }),

    availabilityCard(d),
    economicsCard(d),

    ...planCards(d),

    traitsCard(d),
    card({
      span: 4, title: "Booking lead time", sub: "Days between booking and arrival",
      body: columnChart(d.lead_time.map(r => ({ x: r.label.replace(" days", "d"), n: r.n })),
        [{ key: "n", name: "Bookings", color: "var(--s7)" }], { height: 250 }),
      table: dataTable(["Lead time", "Bookings"], d.lead_time.map(r => [r.label, r.n])),
    }),
    card({
      span: 4, title: "What guests told us", sub: "Interests from the optional pre-arrival checklist",
      body: Object.keys(d.interests).length
        ? hBars(Object.entries(d.interests).map(([i, n]) => ({ label: titleCase(i), value: n, color: "var(--s3)", sub: "Guests interested" })))
          + (Object.keys(d.occasion_tags).length ? `<div class="section-title" style="margin-top:16px">Occasions tagged from notes</div>
            <div class="badge-row" style="margin:0">${Object.entries(d.occasion_tags).map(([o, n]) => `<span class="badge occasion">${esc(OCCASION_LABELS[o] || o)} · ${n}</span>`).join("")}</div>` : "")
        : `<div class="muted">No checklist answers yet.</div>`,
      table: dataTable(["Interest", "Guests"], Object.entries(d.interests).map(([i, n]) => [titleCase(i), n])),
    }),
  ].join("");

  document.getElementById("overview-grid").innerHTML = html;
  hydrateCharts(document.getElementById("overview-grid"));
  const runCta = document.getElementById("hero-run");
  if (runCta) runCta.onclick = () => startLiveRun();
  document.querySelectorAll("#overview-grid [data-filter-link]").forEach(a => a.onclick = () => {
    activeFilter = a.dataset.filterLink;  // the Weekly plan opens on that filter
  });
}

const TRAIT_COLORS = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s5)"];
function traitBar(obj, nameFn) {
  const entries = Object.entries(obj);
  return segBar(entries.map(([k, n], i) => ({ label: nameFn(k), value: n, color: k === "not answered" ? "var(--axis)" : TRAIT_COLORS[i % TRAIT_COLORS.length] })));
}
function traitsCard(d) {
  const t = d.traits;
  const pretty = k => ({ not_sure: "Not sure", non_refundable: "Non-refundable", "not answered": "Not answered" })[k] || titleCase(k);
  return card({
    span: 4, title: "Guest traits", sub: "From booking details and checklist answers only (R-ETH-04)",
    body: `<div class="section-title" style="margin-top:0">Arriving by</div>${traitBar(t.arriving_by, pretty)}
      <div class="section-title">Rate plan</div>${traitBar(t.rate_plan, pretty)}
      <div class="section-title">Channel</div>${traitBar(d.channels, channelName)}
      <div class="mini-stats"><span><b>${num(t.with_children)}</b> with kids</span><span><b>${num(t.pets)}</b> with pets</span>
        <span><b>${num(t.loyalty)}</b> loyalty</span><span><b>${num(t.returning)}</b> returning</span></div>`,
    table: dataTable(["Trait", "Value", "Guests"], [
      ...Object.entries(t.arriving_by).map(([k, n]) => ["Arriving by", pretty(k), n]),
      ...Object.entries(t.rate_plan).map(([k, n]) => ["Rate plan", pretty(k), n]),
      ...Object.entries(d.channels).map(([k, n]) => ["Channel", channelName(k), n]),
      ["With kids", "", t.with_children], ["With pets", "", t.pets], ["Loyalty members", "", t.loyalty], ["Returning", "", t.returning]]),
  });
}

function heroCard(d) {
  const plan = d.plan;
  if (!plan) {
    return `<div class="card hero span-6">
      <div class="hero-eyebrow">Weekly perk plan</div>
      <div class="hero-figure" style="font-size:40px">No perks offered yet</div>
      <div class="hero-note">Watch the agent take each of this week's ${num(d.kpis.arrivals)} arrivals through the rules, one at a time. Every perk it picks is one the hotel can deliver, fits the booking, is priced above its minimum, and is ranked by expected profit.</div>
      <div class="hero-empty-steps"><span>1 · Check availability</span><span>2 · Apply price rules</span><span>3 · Rank by expected profit</span></div>
      <button class="btn-light" id="hero-run">${ICONS.bolt} Start the live run</button>
    </div>`;
  }
  const uplift = plan.total_expected_profit - plan.easiest_yes_expected_profit;
  const upliftPct = plan.easiest_yes_expected_profit ? uplift / plan.easiest_yes_expected_profit : 0;
  const byCat = {};
  for (const [p, v] of Object.entries(plan.expected_profit_by_perk)) byCat[perkCategory(p)] = (byCat[perkCategory(p)] || 0) + v;
  const parts = CATEGORY_ORDER.filter(c => byCat[c]).map(c => ({ label: CATEGORY_META[c].name, value: byCat[c], color: CATEGORY_META[c].color }));
  const [whole, cents] = plan.total_expected_profit.toFixed(2).split(".");
  const o = plan.outcomes || {};
  const inProgress = plan.live && plan.processed < plan.total;
  return `<div class="card hero span-6">
    <div class="hero-eyebrow">${inProgress ? `Live run · ${num(plan.processed)} of ${num(plan.total)} guests so far` : "Expected perk profit · this week"}</div>
    <div class="hero-figure">$${Number(whole).toLocaleString()}<small>.${cents}</small></div>
    <div><span class="hero-delta">${ICONS.trend} ${uplift >= 0 ? "+" : "−"}${money(Math.abs(uplift), 2)} (${uplift >= 0 ? "+" : "−"}${pct(Math.abs(upliftPct))}) vs. offering each guest their most likely yes</span></div>
    <div class="hero-note">${num(plan.offers)} offers · average acceptance chance ${pct(plan.avg_likelihood, 1)}. Ranked by price minus cost, times the chance the guest says yes.</div>
    <div class="hero-banked">
      <div><span class="k">Confirmed profit</span><b>${money(plan.confirmed_profit, 2)}</b><span class="s">${num(o.confirmed || 0)} perk${o.confirmed === 1 ? "" : "s"} confirmed · ${num(o.declined || 0)} declined</span></div>
      <div><span class="k">Awaiting staff</span><b class="muted-b">${money(plan.pending_profit, 2)}</b><span class="s">${num(plan.pending_count)} request${plan.pending_count === 1 ? "" : "s"} · added once staff confirm</span></div>
    </div>
    <div class="hero-bar">${segBar(parts, { fmt: v => money(v, 2) })}</div>
  </div>`;
}

// Where the profit numbers come from. Every figure is summed from this
// hotel's saved plan: each offer's price minus cost (hotel config) times the
// model's acceptance chance, and the outcomes of the simulated guest answers.
function profitBreakdownCard(plan) {
  const uplift = plan.total_expected_profit - plan.easiest_yes_expected_profit;
  const accepted = Object.entries(plan.accepted_by_perk || {})
    .map(([perk, a]) => ({ perk, ...a, total: a.confirmed_profit + a.pending_profit }))
    .sort((a, b) => b.total - a.total);
  const o = plan.outcomes || {};
  const answered = (o.confirmed || 0) + (o.pending || 0) + (o.declined || 0) + (o.sold_out || 0) + (o.expired || 0);
  const col = (k, v, s, cls = "") => `<div class="pb-col ${cls}"><span class="k">${k}</span><b>${v}</b><span class="s">${s}</span></div>`;
  const body = `
    <div class="pb-grid">
      ${col("1 · Total expected profit", money(plan.total_expected_profit, 2),
        `Sum over ${num(plan.offers)} offers of (price − cost) × the model's chance the guest says yes. This is the big number above.`)}
      ${col("2 · If we offered the most likely yes", money(plan.easiest_yes_expected_profit, 2),
        `Same guests, same eligible perks, same threshold; only the pick changes. Profit-ranking picked a different perk for ${num(plan.changed_by_profit)} of ${num(plan.model_ranked_offers)} model-ranked offers.`)}
      ${col("Difference (1 − 2)", `${uplift >= 0 ? "+" : "−"}${money(Math.abs(uplift), 2)}`,
        "Expected profit gained by ranking on profit instead of on the easiest yes (R-OPS-04).", uplift >= 0 ? "good" : "bad")}
      ${col("3 · Profit from accepted offers", money(plan.confirmed_profit, 2),
        `Earned from ${num(o.confirmed || 0)} confirmed perk${o.confirmed === 1 ? "" : "s"}. Another ${money(plan.pending_profit, 2)} from ${num(plan.pending_count)} accepted request${plan.pending_count === 1 ? "" : "s"} is added once staff confirm (R-OPS-03).`)}
    </div>
    <div class="section-title">Accepted offers by perk</div>
    ${accepted.length ? `<table class="compare-table pb-table">
      <thead><tr><th>Perk</th><th>Profit each</th><th>Confirmed</th><th>Confirmed profit</th><th>Awaiting staff</th><th>Not yet counted</th></tr></thead>
      <tbody>${accepted.map(a => `<tr><td><span class="perk-cell">${perkIcon(a.perk)}${esc(perkName(a.perk))}</span></td>
        <td>${money(a.margin)}</td><td>${num(a.confirmed)}</td><td><b>${money(a.confirmed_profit, 2)}</b></td>
        <td>${num(a.pending)}</td><td class="muted">${money(a.pending_profit, 2)}</td></tr>`).join("")}
      <tr class="total"><td>Total</td><td></td><td>${num(o.confirmed || 0)}</td><td><b>${money(plan.confirmed_profit, 2)}</b></td>
        <td>${num(plan.pending_count)}</td><td class="muted">${money(plan.pending_profit, 2)}</td></tr></tbody></table>`
      : `<div class="muted">No guest has accepted an offer yet.</div>`}
    <div class="hint" style="margin-top:10px">Guest answers in this demo are simulated: each guest says yes with the model's own chance for that perk (a seeded draw), or by your Accept/Decline clicks. ${num(answered)} guests have answered so far. Prices and costs are the hotel's own; no number on this page is typed in by hand.</div>`;
  return card({
    span: 12, title: "Where the profit numbers come from", sub: "Expected profit for the plan, the easiest-yes comparison, and profit from accepted offers",
    body,
    table: dataTable(["Perk", "Profit each", "Confirmed", "Confirmed profit", "Awaiting staff", "Not yet counted"],
      accepted.map(a => [perkName(a.perk), money(a.margin), a.confirmed, money(a.confirmed_profit, 2), a.pending, money(a.pending_profit, 2)])),
  });
}

function availabilityCard(d) {
  const a = d.availability;
  const finite = a.checkable_perks.flatMap(p => a.dates.map(dt => a.cells[dt].perks[p])).filter(v => v !== null && v !== undefined && v < 900);
  const max = Math.max(...finite, 1);
  const shade = v => {
    const step = Math.min(7, Math.max(1, Math.ceil((v / max) * 6)));
    return { bg: `var(--seq-${step})`, fg: step >= 4 ? "#fff" : "var(--ink)" };
  };
  const cols = `minmax(120px, 1.3fr) repeat(${a.dates.length}, minmax(44px, 1fr))`;
  let cells = `<div></div>` + a.dates.map(dt => `<div class="hd"><b>${a.cells[dt].weekday}</b>${fmtDate(dt, { day: "numeric" })}</div>`).join("");
  let fullCount = 0;
  a.checkable_perks.forEach((p, ri) => {
    cells += `<div class="rl">${perkIcon(p)}${esc(perkName(p))}</div>`;
    a.dates.forEach((dt, ci) => {
      const c = a.cells[dt];
      const v = c.perks[p];
      const delay = `animation-delay:${(ri * a.dates.length + ci) * 12}ms`;
      const label = `${perkName(p)} · ${c.weekday} ${fmtDate(dt)}`;
      if (c.status === "down") {
        cells += `<div class="cell down" style="${delay}" ${tipAttr(tipHTML(label, [["", "System down", "Treated as request-only (R-OPS-01)"]]))}>Request</div>`;
      } else if (v === 0) {
        fullCount++;
        cells += `<div class="cell full" style="${delay}" ${tipAttr(tipHTML(label, [["var(--critical)", "Open", "0, so it's never offered"]]))}>Full</div>`;
      } else if (v >= 900) {
        cells += `<div class="cell unlimited" style="${delay}" ${tipAttr(tipHTML(label, [["", "Open", "No practical limit"]]))}>∞</div>`;
      } else {
        const s = shade(v);
        cells += `<div class="cell" style="background:${s.bg};color:${s.fg};${delay}" ${tipAttr(tipHTML(label, [[s.bg, "Open slots", v]]))}>${v}</div>`;
      }
    });
  });
  const key = `<div class="heat-key"><span class="k">Fewer open <span class="ramp">${[1, 2, 3, 4, 5, 6].map(i => `<i style="background:var(--seq-${i})"></i>`).join("")}</span> More open</span>
    <span class="k"><i style="background:var(--critical-wash);box-shadow:inset 0 0 0 1px var(--critical)"></i>Full, never offered</span>
    <span class="k"><i style="background:repeating-linear-gradient(135deg,#F2ECE2 0 3px,#E2D9CA 3px 4px)"></i>Can't check, so request-only</span></div>`;
  const table = dataTable(["Perk", ...a.dates.map(dt => fmtDate(dt))],
    a.checkable_perks.map(p => [perkName(p), ...a.dates.map(dt => a.cells[dt].status === "down" ? "request-only" : (a.cells[dt].perks[p] >= 900 ? "unlimited" : a.cells[dt].perks[p]))]));
  return card({
    span: 7, title: "Perk availability", tag: `${fullCount} full slots`,
    sub: "Open capacity per stay date for perks we can check. A full perk is never offered (R-OPS-01).",
    body: `<div class="heat" style="grid-template-columns:${cols}">${cells}</div>${key}`,
    table,
  });
}

function economicsCard(d) {
  const maxPrice = Math.max(...d.catalog.map(p => p.price));
  const rows = d.catalog.map((p, i) => {
    const w = v => (v / maxPrice) * 100;
    const tip = tipHTML(p.display_name, [["", "Price (same for every guest)", money(p.price)], ["var(--axis)", "Cost", money(p.cost)],
      [perkColor(p.perk), "Profit", money(p.margin)], ["", "Minimum price", money(p.min_price)], ["", "Availability", p.checkable ? "Checkable" : "Request-only"]]);
    return `<div class="hbar mark" ${tipAttr(tip)}>
      <div class="hbar-label">${perkIcon(p.perk)}<span>${esc(perkName(p.perk))}</span></div>
      <div class="econ-track">
        <b class="grow-x" style="width:${w(p.cost)}%;background:var(--axis);animation-delay:${i * 50}ms"></b>
        <b class="grow-x" style="left:calc(${w(p.cost)}% + 2px);width:calc(${w(p.margin)}% - 2px);background:${perkColor(p.perk)};animation-delay:${i * 50 + 80}ms"></b>
        <em style="left:${w(p.min_price)}%"></em>
      </div>
      <div class="hbar-val">${money(p.margin)}<span class="muted"> / ${money(p.price)}</span></div>
    </div>`;
  }).join("");
  return card({
    span: 5, title: "Perk economics", sub: "Profit per perk sold: price minus agreed cost. Prices are fixed and the same for every guest (R-ETH-03).",
    body: `<div class="chart hbars">${rows}</div>
      <div class="legend"><span><i style="background:var(--axis)"></i>Cost</span><span><i style="background:var(--brand)"></i>Profit (perk color)</span><span><i style="background:var(--ink);width:2px;border-radius:1px"></i>Minimum price</span></div>`,
    table: dataTable(["Perk", "Price", "Cost", "Profit", "Min price", "Checkable"],
      d.catalog.map(p => [perkName(p.perk), money(p.price), money(p.cost), money(p.margin), money(p.min_price), p.checkable ? "yes" : "request-only"])),
  });
}

function planCards(d) {
  const plan = d.plan;
  if (!plan) {
    return [
      card({ span: 4, title: "Offer mix", sub: "Which perk each guest gets", body: lockedState("Waiting for the weekly plan", "Start the live run to see the offer mix.") }),
      card({ span: 4, title: "How each choice was made", sub: "Rules first, then the model", body: lockedState("Waiting for the weekly plan", "Rule activity shows up here.") }),
      card({ span: 4, title: "Review queue", sub: "Bookings a person should check", body: lockedState("Waiting for the weekly plan", "Flags show up here.") }),
    ];
  }
  const offers = Object.entries(plan.offers_by_perk).sort((a, b) => b[1] - a[1]);
  const offerBars = hBars(offers.map(([p, n]) => ({
    label: perkName(p), value: n, color: perkColor(p),
    tip: tipHTML(perkName(p), [[perkColor(p), "Offers", n], ["", "Expected profit", money(plan.expected_profit_by_perk[p], 2)]]),
  })));

  const sources = Object.keys(SOURCE_META).filter(s => plan.source_mix[s])
    .map(s => ({ label: SOURCE_META[s].label, value: plan.source_mix[s], color: SOURCE_META[s].color }));
  const rules = Object.entries(plan.removals_by_rule);
  const outcomes = OUTCOME_ORDER.filter(s => (plan.outcomes || {})[s])
    .map(s => ({ label: OUTCOME_META[s].label, value: plan.outcomes[s], color: OUTCOME_META[s].color }));

  const flags = Object.entries(plan.flags).sort((a, b) => b[1] - a[1]);

  return [
    card({
      span: 4, title: "Offer mix", sub: `${num(plan.offers)} offers this week`, body: offerBars,
      table: dataTable(["Perk", "Offers", "Expected profit"], offers.map(([p, n]) => [perkName(p), n, money(plan.expected_profit_by_perk[p], 2)])),
    }),
    card({
      span: 4, title: "How each choice was made", sub: "Rules decide what's allowed. The model only estimates the chance of a yes.",
      body: segBar(sources, { tall: true })
        + `<div class="section-title">Rule activity</div><div class="kv">${rules.length
          ? rules.map(([r, n]) => `<div class="r"><span class="rule-id">${esc(r)}</span><span class="k">${esc(RULE_TEXT[r] || "Removed by rule")}</span><span class="v">${num(n)} <span class="muted">perks</span></span></div>`).join("")
          : `<div class="muted">No perks removed by rules.</div>`}</div>`
        + `<div class="section-title">Where every booking ended up</div>${segBar(outcomes)}`,
      table: dataTable(["Decision path", "Bookings"], sources.map(s => [s.label, s.value])),
    }),
    card({
      span: 4, title: "Review queue", sub: `${num(plan.flagged_bookings)} bookings flagged. A booking can have several flags.`,
      tag: plan.flagged_bookings ? "Needs you" : "",
      body: flags.length
        ? hBars(flags.map(([f, n]) => ({ label: titleCase(f), value: n, color: "var(--warning)", sub: "Bookings" })))
          + `<div style="margin-top:16px"><a class="small" href="#/plan" style="color:var(--brand-ink);font-weight:700;text-decoration:none;font-size:12.5px">Open the weekly plan →</a></div>`
        : `<div class="muted">Nothing flagged.</div>`,
      table: dataTable(["Flag", "Bookings"], flags.map(([f, n]) => [titleCase(f), n])),
    }),
  ];
}

loadHotels();

// =====================================================================
// NETWORK (our team only, R-PRIV-04). Never shown inside a hotel workspace:
// hotels appear by letter, numbers are aggregates, and every pick is scored
// against the simulated guest behaviour (made-up data).
// =====================================================================

const HOTEL_COLORS = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s7)"];
function hotelColor(letters, h) { return HOTEL_COLORS[letters.indexOf(h) % HOTEL_COLORS.length]; }

async function loadNetwork() {
  const grid = document.getElementById("network-grid");
  if (!grid.children.length) grid.innerHTML = `<div class="card span-12"><div class="spinner">Loading network…</div></div>`;
  const data = await (await fetch("/api/team/network")).json();
  renderNetwork(data);
}

// Two bars per row (a = before / without, b = ours), sharing one scale.
function pairedBars(rows, { fmt, max, aName, bName, aColor = "var(--axis)", bColor = "var(--brand)" }) {
  const m = max ?? Math.max(...rows.flatMap(r => [r.a, r.b]), 1e-9);
  const bar = (v, c, i) => `<div class="hbar-track"><b class="grow-x" style="width:${Math.max(0.5, (v / m) * 100)}%;background:${c};animation-delay:${i * 50}ms"></b></div>`;
  return `<div class="chart pairs">${rows.map((r, i) => `
    <div class="pair mark" ${tipAttr(tipHTML(r.label, [[aColor, aName, fmt(r.a)], [bColor, bName, fmt(r.b)]]))}>
      <div class="pair-label">${esc(r.label)}${r.note ? `<small>${r.note}</small>` : ""}</div>
      <div class="pair-bars">
        <div class="pair-row"><span class="pair-name">${esc(aName)}</span>${bar(r.a, aColor, i)}<span class="hbar-val">${esc(fmt(r.a))}</span></div>
        <div class="pair-row"><span class="pair-name">${esc(bName)}</span>${bar(r.b, bColor, i)}<span class="hbar-val">${esc(fmt(r.b))}</span></div>
      </div>
    </div>`).join("")}</div>`;
}

function renderNetwork(d) {
  const grid = document.getElementById("network-grid");
  const weeks = d.pilot_weeks;
  const first = weeks[0].overall, last = weeks[weeks.length - 1].overall;
  const m = d.model;
  const live = m.version > 0;
  const now = m.current;
  const labels = [...weeks.map(w => `Wk ${w.week}`), ...(live ? [`Live v${m.version}`] : [])];
  const series = key => [...weeks.map(w => w.overall[key]), ...(live ? [now[key]] : [])];
  const pp = v => `${Number(v).toFixed(1)} pp`;
  const usd = v => money(v, 2);
  const learned = d.pooled_offers + m.live_included;

  const banner = `<div class="card span-12 team-banner">
    <div class="stat-icon tone-brand">${ICONS.shield}</div>
    <div><b>Our team only.</b> No hotel workspace links to or loads this page (R-PRIV-04). Hotels are shown by letter, and every number is a total across guests: no names, emails, notes or booking IDs.
      <div class="muted">Picks are scored against simulated guest behaviour, which the model never reads. Made-up data shows the system learning; only a real pilot can show real guests accept more.</div></div>
  </div>`;

  const stats = `<div class="span-12 stat-grid stat-grid-4">
    ${statCard({ icon: ICONS.layers, tone: "tone-brand", label: "Hotels in the network", value: num(d.hotels.length),
      foot: `Learned from ${num(learned)} offers${m.live_included ? `, ${num(m.live_included)} of them live` : ""}` })}
    ${statCard({ icon: ICONS.percent, tone: "tone-blue", label: "Prediction error", value: pp(now.prediction_error_pp),
      foot: `Was ${pp(first.prediction_error_pp)} after week 1` })}
    ${statCard({ icon: ICONS.trend, tone: "tone-good", label: "Expected profit per emailed booking", value: usd(now.profit_per_booking),
      foot: `${now.profit_per_booking >= first.profit_per_booking ? "+" : "−"}${usd(Math.abs(now.profit_per_booking - first.profit_per_booking))} since week 1 · usual email ${usd(now.baseline_profit_per_booking)}` })}
    ${statCard({ icon: ICONS.check, tone: "tone-warn", label: "Picks that match the best perk", value: pct(now.best_pick_share),
      foot: `Was ${pct(first.best_pick_share)} after week 1`, meter: now.best_pick_share })}
  </div>`;

  const errorCard = card({ span: 6, title: "Prediction error by week",
    sub: "Average gap between the model's chance of a yes and how simulated guests really behave. Lower is better.",
    body: lineChart(labels, [{ name: "Prediction error", color: "var(--s1)", values: series("prediction_error_pp") }], { fmt: v => `${Number(v).toFixed(v < 10 ? 1 : 0)} pp`, zero: true }),
    table: dataTable(["Week", "Offers learned from", "Prediction error"],
      [...weeks.map(w => [`Week ${w.week}`, num(w.offers_learned_from), pp(w.overall.prediction_error_pp)]),
       ...(live ? [[`Live v${m.version}`, num(learned), pp(now.prediction_error_pp)]] : [])]) });

  const profitCard = card({ span: 6, title: "Expected profit per emailed booking by week",
    sub: "This week's bookings at all five hotels, picked by each week's model. Dashed lines don't depend on the model.",
    body: lineChart(labels, [{ name: "Our picks", color: "var(--brand)", values: series("profit_per_booking") }],
      { fmt: v => "$" + (+Number(v).toFixed(2)), refs: [
        { name: `Best possible ${usd(last.best_profit_per_booking)}`, value: last.best_profit_per_booking, color: "var(--ink-3)" },
        { name: `Usual email ${usd(last.baseline_profit_per_booking)}`, value: last.baseline_profit_per_booking, color: "var(--axis)" }] }),
    table: dataTable(["Week", "Our picks", "Usual email", "Best possible", "Best-pick share"],
      [...weeks.map(w => [`Week ${w.week}`, usd(w.overall.profit_per_booking), usd(w.overall.baseline_profit_per_booking), usd(w.overall.best_profit_per_booking), pct(w.overall.best_pick_share)]),
       ...(live ? [[`Live v${m.version}`, usd(now.profit_per_booking), usd(now.baseline_profit_per_booking), usd(now.best_profit_per_booking), pct(now.best_pick_share)]] : [])]) });

  const keys = d.hotels.map(h => ({ key: h, name: `Hotel ${h}`, color: hotelColor(d.hotels, h) }));
  const contribCard = card({ span: 7, title: "Offers the network learned from each week, by hotel",
    sub: "Every hotel's accepted and declined offers train one shared model. Volume grows as the hotels warm up.",
    body: columnChart(weeks.map(w => ({ x: `Wk ${w.week}`, ...w.contributed_by_hotel })), keys, { labelTotals: false }),
    table: dataTable(["Week", ...d.hotels.map(h => `Hotel ${h}`), "Total"],
      weeks.map(w => [`Week ${w.week}`, ...d.hotels.map(h => num(w.contributed_by_hotel[h] || 0)), num(w.offers_this_week)])) });

  const alone = d.network_vs_alone;
  const aloneCard = card({ span: 5, title: "Each hotel: on its own vs. on the network",
    sub: "Prediction error when a hotel trains only on its own offers, against the shared model.",
    body: pairedBars(alone.map(a => ({ label: `Hotel ${a.hotel}`, a: a.alone.prediction_error_pp, b: a.network.prediction_error_pp,
      note: `${num(a.own_offers)} own offers · ${a.network.profit_per_booking >= a.alone.profit_per_booking ? "+" : "−"}${usd(Math.abs(a.network.profit_per_booking - a.alone.profit_per_booking))} per booking on the network` })),
      { fmt: pp, aName: "Alone", bName: "Network" }),
    table: dataTable(["Hotel", "Own offers", "Error alone", "Error on network", "Profit/booking alone", "Profit/booking on network"],
      alone.map(a => [`Hotel ${a.hotel}`, num(a.own_offers), pp(a.alone.prediction_error_pp), pp(a.network.prediction_error_pp), usd(a.alone.profit_per_booking), usd(a.network.profit_per_booking)])) });

  const byHotel = (live && now.by_hotel) ? now.by_hotel : weeks[weeks.length - 1].by_hotel;
  const hotelCard = card({ span: 7, title: "This week at each hotel: expected profit per emailed booking",
    sub: "The hotel's usual one-perk-per-segment email, against the perk our model picks for each guest.",
    body: pairedBars(d.hotels.map(h => {
      const b = byHotel[h];
      const lift = b.baseline_profit_per_booking ? (b.profit_per_booking / b.baseline_profit_per_booking - 1) : 0;
      return { label: `Hotel ${h}`, a: b.baseline_profit_per_booking, b: b.profit_per_booking,
        note: `${num(b.bookings)} bookings · ${lift >= 0 ? "+" : "−"}${pct(Math.abs(lift))} vs. usual email · chance of a yes ${pct(b.baseline_accept_rate)} → ${pct(b.accept_rate)}` };
    }), { fmt: usd, aName: "Usual email", bName: "Our picks" }),
    table: dataTable(["Hotel", "Bookings", "Usual email", "Our picks", "Best possible", "Chance of a yes (usual → ours)"],
      d.hotels.map(h => { const b = byHotel[h]; return [`Hotel ${h}`, num(b.bookings), usd(b.baseline_profit_per_booking), usd(b.profit_per_booking), usd(b.best_profit_per_booking), `${pct(b.baseline_accept_rate)} → ${pct(b.accept_rate)}`]; })) });

  const L = d.live;
  const hist = m.history.slice().reverse();
  const liveCard = card({ span: 5, title: "Live learning", tag: `Model v${m.version}`,
    sub: "Every guest answer in the demo becomes an anonymized cell (party type, perk, signal, lead time, rate plan, yes or no). The model retrains at the start of the next weekly run, never during one (R-OPS-07).",
    body: `<div class="live-learn">
        <div class="ll-stats">
          <div><b>${num(L.answers)}</b><span>guest answers</span></div>
          <div><b>${num(L.yes)}</b><span>said yes</span></div>
          <div><b>${num(L.not_yet_learned)}</b><span>waiting to be learned</span></div>
        </div>
        <div class="ll-hotels">${d.hotels.map(h => `<span><i style="background:${hotelColor(d.hotels, h)}"></i>Hotel ${h} <b>${num((L.by_hotel[h] || {}).answers || 0)}</b></span>`).join("")}</div>
        <button class="btn-primary" id="retrain-btn" ${L.not_yet_learned ? "" : "disabled"}>${ICONS.bolt} ${L.not_yet_learned ? `Retrain now on ${num(L.not_yet_learned)} new answer${L.not_yet_learned === 1 ? "" : "s"}` : "Up to date: nothing new to learn"}</button>
        ${L.answers ? "" : `<div class="muted ll-hint">No answers yet. Start a live run in any hotel's Weekly plan, or accept and decline offers by hand.</div>`}
        ${hist.length ? dataTable(["Version", "Live answers", "Error", "Profit / booking"],
          hist.map(v => [`v${v.version}`, num(v.live_included), pp(v.prediction_error_pp), usd(v.profit_per_booking)])) : ""}
      </div>` });

  grid.innerHTML = banner + stats + errorCard + profitCard + contribCard + aloneCard + hotelCard + liveCard;
  hydrateCharts(grid);
  const btn = document.getElementById("retrain-btn");
  if (btn) btn.onclick = async () => {
    btn.disabled = true;
    btn.textContent = "Retraining…";
    renderNetwork(await (await fetch("/api/team/network/retrain", { method: "POST" })).json());
  };
}
