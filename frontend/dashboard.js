// Overview (this hotel only) and Network trends (pooled, anonymized) pages.

const dashboardCache = { overview: null, network: null };

const SOURCE_META = {
  likelihood_choice: { label: "Profit-ranked pick", color: "var(--brand)" },
  segment_default: { label: "Segment default", color: "var(--s3)" },
  specialist_override: { label: "Specialist override", color: "var(--s4)" },
  no_offer: { label: "No offer", color: "var(--ink-3)" },
  unreachable: { label: "Unreachable", color: "var(--axis)" },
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
  dashboardCache.overview = data;
  overviewDirty = false;
  renderOverview(data);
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
      ${statCard({ icon: ICONS.mail, tone: "tone-blue", label: "Reachable by email", value: `${num(k.reachable)}<small class="muted"> / ${num(k.arrivals)}</small>`,
        meter: k.reachable / (k.arrivals || 1), meterColor: "var(--s1)", foot: pct(k.reachable / (k.arrivals || 1)) })}
      ${statCard({ icon: ICONS.check, tone: "tone-good", label: "Checklist answered", value: `${num(k.checklist_answered)}<small class="muted"> / ${num(k.arrivals)}</small>`,
        meter: k.checklist_answered / (k.arrivals || 1), meterColor: "var(--good)", foot: `${pct(k.checklist_answered / (k.arrivals || 1))} · optional (R-PRIV-03)` })}
      ${plan
        ? statCard({ icon: ICONS.eye, tone: "tone-warn", label: "Waiting for your review", value: num((plan.outcomes || {}).held || 0),
            foot: `${num(plan.flagged_bookings)} flagged in total · <a href="#/plan" style="color:var(--brand-ink);font-weight:700;text-decoration:none">Review →</a>` })
        : statCard({ icon: ICONS.eye, tone: "tone-warn", label: "Likely to need a human look", value: num(k.review_signals),
            foot: "Notes, VIP or returning guests" })}
    </div>`,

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
    <div class="hero-note">${num(plan.offers)} offers · average acceptance chance ${pct(plan.avg_likelihood, 1)}.
      ${o.confirmed ? `<b>${money(plan.confirmed_profit)} profit confirmed</b> from ${num(o.confirmed)} accepted offers; ${num(o.declined || 0)} declined.` : "Ranked by price minus cost, times the chance the guest says yes."}</div>
    <div class="hero-bar">${segBar(parts, { fmt: v => money(v, 2) })}</div>
  </div>`;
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
    cells += `<div class="rl"><i style="background:${perkColor(p)}"></i>${esc(perkName(p))}</div>`;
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
    <span class="k"><i style="background:repeating-linear-gradient(135deg,#f1f2f7 0 3px,#d9dce6 3px 4px)"></i>Can't check, so request-only</span></div>`;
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
      <div class="hbar-label"><i style="background:${perkColor(p.perk)}"></i><span>${esc(perkName(p.perk))}</span></div>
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

function liftText(r) {
  if (r.rate_without > 0) return (r.rate_with / r.rate_without).toFixed(1) + "×";
  return r.rate_with > 0 ? "new" : "—";
}

function signalCard(n) {
  const rows = [...n.signal_lift].sort((a, b) => (b.rate_with - b.rate_without) - (a.rate_with - a.rate_without));
  const max = Math.max(...rows.map(r => Math.max(r.rate_with, r.rate_without)), 0.01);
  const body = rows.length ? `<div class="chart dumbbells">${rows.map((r, i) => {
    const a = (r.rate_without / max) * 100, b = (r.rate_with / max) * 100;
    const lo = Math.min(a, b), hi = Math.max(a, b);
    return `<div class="db mark" ${tipAttr(tipHTML(perkName(r.perk), [["var(--axis)", "No matching answer", pct(r.rate_without, 1)], [perkColor(r.perk), "Checklist points at it", pct(r.rate_with, 1)], ["", "Lift", liftText(r)]]))}>
      <div class="hbar-label"><i style="background:${perkColor(r.perk)}"></i><span>${esc(perkName(r.perk))}</span></div>
      <div class="db-track"><span class="db-line grow-x" style="left:${lo}%;width:${hi - lo}%;animation-delay:${i * 40}ms"></span>
        <span class="db-dot off" style="left:${a}%"></span><span class="db-dot on" style="left:${b}%;background:${perkColor(r.perk)}"></span></div>
      <div class="hbar-val">${liftText(r)}</div>
    </div>`;
  }).join("")}</div>
  <div class="legend"><span><i style="background:var(--axis);border-radius:50%"></i>No matching checklist answer</span><span><i style="background:var(--ink-2);border-radius:50%"></i>Guest's answers point at the perk (perk's category color)</span></div>`
    : lockedState("No data", "No perk has offers both with and without a matching checklist answer.");
  return card({
    span: 6, title: "What moves a yes", sub: "Acceptance when the guest's checklist answers, occasion or past purchases point at the perk, vs. when they don't",
    body,
    table: dataTable(["Perk", "Without", "With", "Lift"], rows.map(r => [perkName(r.perk), pct(r.rate_without, 1), pct(r.rate_with, 1), liftText(r)])),
  });
}

// =====================================================================
// NETWORK TRENDS (pooled, anonymized)
// =====================================================================

async function loadNetwork(hotelId) {
  const grid = document.getElementById("network-grid");
  if (dashboardCache.network && dashboardCache.network._hotel === hotelId) return;
  grid.innerHTML = `<div class="card span-12"><div class="spinner">Loading network trends…</div></div>`;
  const data = await (await fetch(`/api/hotels/${hotelId}/network`)).json();
  if (hotelId !== hotelSelect.value) return;
  data._hotel = hotelId;
  dashboardCache.network = data;
  renderNetwork(data);
}

function renderNetwork(n) {
  const t = n.totals;
  const hotel = currentHotel();
  const diffs = n.picks.filter(p => p.most_likely.perk !== p.most_profit.perk);

  // Segment × perk heatmap
  const rates = n.segments.flatMap(s => n.perks.map(p => n.heatmap[s]?.[p]?.rate)).filter(v => v !== null && v !== undefined);
  const maxRate = Math.max(...rates, 0.01);
  const cols = `minmax(150px, 1.4fr) repeat(${n.perks.length}, minmax(56px, 1fr))`;
  const SHORT = { couples_massage: "Couples massage", dinner_for_two: "Dinner", breakfast_for_two: "Breakfast", bottle_of_wine: "Wine",
    celebration_package: "Celebrate", airport_transfer: "Airport", bike_rental: "Bikes", kids_welcome_kit: "Kids' kit",
    pet_package: "Pets", wifi_premium: "Wi-Fi", upgrade: "Upgrade", late_checkout: "Late out", early_checkin: "Early in" };
  let cells = `<div></div>` + n.perks.map(p => `<div class="hd nhd" title="${esc(perkName(p))}"><i style="background:${perkColor(p)}"></i><b>${esc(SHORT[p] || perkName(p))}</b></div>`).join("");
  n.segments.forEach((s, ri) => {
    const row = n.heatmap[s] || {};
    const best = Object.entries(row).filter(([, c]) => c.rate !== null).sort((a, b) => b[1].rate - a[1].rate)[0]?.[0];
    cells += `<div class="rl">${esc(segmentLabel(s))}</div>`;
    n.perks.forEach((p, ci) => {
      const c = row[p];
      const delay = `animation-delay:${(ri * n.perks.length + ci) * 6}ms`;
      if (!c) { cells += `<div class="cell unlimited" style="${delay}">—</div>`; return; }
      const step = Math.min(7, Math.max(0, Math.round((c.rate / maxRate) * 7)));
      const fg = step >= 4 ? "#fff" : "var(--ink)";
      cells += `<div class="cell ${p === best ? "best" : ""}" style="background:var(--seq-${step});color:${fg};${delay}"
        ${tipAttr(tipHTML(`${segmentLabel(s)} · ${perkName(p)}`, [["", "Acceptance rate", pct(c.rate, 1)], ["", "Accepted", `${num(c.accepted)} of ${num(c.offered)}`]]))}>${pct(c.rate)}</div>`;
    });
  });

  const byPerk = [...n.by_perk].sort((a, b) => b.rate - a.rate);
  const bySeg = [...n.by_segment].sort((a, b) => b.rate - a.rate);
  const pickOpt = (o, highlight) => `<div class="opt"><i style="background:${perkColor(o.perk)}"></i><span class="nm" ${highlight ? 'style="font-weight:800"' : ""}>${esc(perkName(o.perk))}</span>
    <span class="rt">${pct(o.rate)}</span><span class="ep">${money(o.expected_profit, 2)}</span></div>`;

  document.getElementById("network-grid").innerHTML = [
    `<div class="banner span-12">
      <div class="ic">${ICONS.shield}</div>
      <div><b>Shared patterns, never shared records</b>
        <p>These trends come from pooled, anonymized offer counts by segment and perk across participating small hotels. No guest records, booking IDs or hotel names are in this data, and no hotel can see another hotel's numbers. This is the same data the likelihood model learns from.</p></div>
      <span class="rule">R-PRIV-02</span>
    </div>`,
    `<div class="span-12 stat-grid four">
      ${statCard({ icon: ICONS.layers, tone: "tone-brand", label: "Offers in the pool", value: num(t.offered), foot: "Past pre-arrival offers" })}
      ${statCard({ icon: ICONS.check, tone: "tone-good", label: "Accepted", value: num(t.accepted), foot: "Guests who said yes" })}
      ${statCard({ icon: ICONS.percent, tone: "tone-blue", label: "Network acceptance rate", value: pct(t.rate, 1),
        meter: t.rate / Math.max(...n.by_perk.map(p => p.rate)), meterColor: "var(--s1)", foot: "vs. best perk" })}
      ${statCard({ icon: ICONS.trend, tone: "tone-warn", label: "Where profit beats popularity", value: `${diffs.length}<small class="muted"> / ${n.picks.length}</small>`,
        foot: "segments, using your prices" })}
    </div>`,
    card({
      span: 12, title: "What each segment says yes to", sub: "Acceptance rate by guest segment and perk. ★ marks each segment's most-accepted perk.",
      body: `<div class="heat nheat" style="grid-template-columns:${cols}">${cells}</div>
        <div class="heat-key"><span class="k">Lower <span class="ramp">${[1, 2, 3, 4, 5, 6, 7].map(i => `<i style="background:var(--seq-${i})"></i>`).join("")}</span> Higher acceptance</span></div>`,
      table: dataTable(["Segment", ...n.perks.map(perkName)], n.segments.map(s => [segmentLabel(s), ...n.perks.map(p => n.heatmap[s]?.[p] ? pct(n.heatmap[s][p].rate, 1) : "—")])),
    }),
    signalCard(n),
    card({
      span: 6, title: "Acceptance by perk", sub: "Across every segment in the pool",
      body: hBars(byPerk.map(p => ({ label: perkName(p.perk), value: p.rate, color: perkColor(p.perk), valueLabel: pct(p.rate, 1),
        tip: tipHTML(perkName(p.perk), [[perkColor(p.perk), "Acceptance", pct(p.rate, 1)], ["", "Accepted", `${num(p.accepted)} of ${num(p.offered)}`]]) }))),
      table: dataTable(["Perk", "Offered", "Accepted", "Rate"], byPerk.map(p => [perkName(p.perk), p.offered, p.accepted, pct(p.rate, 1)])),
    }),
    card({
      span: 8, title: "Most likely yes vs. most profit", tag: hotel.name ? `Your prices · ${hotel.name}` : "Your prices",
      sub: `Network acceptance rates times <b>your</b> hotel's profit per perk. Highlighted rows are where chasing yeses would leave money on the table.`,
      body: `<div class="pick-head"><span>Segment</span><span>Most likely yes · rate · $/offer</span><span>Most profit · rate · $/offer</span></div>
        <div class="picks">${n.picks.map(p => {
          const diff = p.most_likely.perk !== p.most_profit.perk;
          return `<div class="pick ${diff ? "diff" : ""}"><span class="seg">${esc(segmentLabel(p.segment))}</span>${pickOpt(p.most_likely)}${pickOpt(p.most_profit, diff)}</div>`;
        }).join("")}</div>`,
      table: dataTable(["Segment", "Most likely", "Exp. $/offer", "Most profit", "Exp. $/offer"],
        n.picks.map(p => [segmentLabel(p.segment), perkName(p.most_likely.perk), money(p.most_likely.expected_profit, 2), perkName(p.most_profit.perk), money(p.most_profit.expected_profit, 2)])),
    }),
    card({
      span: 4, title: "Acceptance by segment", sub: "Which guests respond most to pre-arrival offers",
      body: hBars(bySeg.map(s => ({ label: segmentLabel(s.segment), value: s.rate, color: "var(--s7)", valueLabel: pct(s.rate, 1),
        tip: tipHTML(segmentLabel(s.segment), [["var(--s7)", "Acceptance", pct(s.rate, 1)], ["", "Accepted", `${num(s.accepted)} of ${num(s.offered)}`]]) }))),
      table: dataTable(["Segment", "Offered", "Accepted", "Rate"], bySeg.map(s => [segmentLabel(s.segment), s.offered, s.accepted, pct(s.rate, 1)])),
    }),
  ].join("");
}

loadHotels();
