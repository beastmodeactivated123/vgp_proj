"""Dashboard data for the specialist's Overview and Network pages (modules 9
and 10's "simple dashboard").

Two strictly separate sources, so no hotel ever sees another hotel's data
(R-PRIV-02):

- `hotel_overview(hotel_id)` reads ONLY that hotel's own folder (bookings,
  config, availability) plus that hotel's own saved plan, if one was run.
- `network_trends(hotel_id)` reads ONLY the pooled, anonymized acceptance
  history (aggregate counts, no hotel or guest identifiers). The requesting
  hotel's own prices are layered on top so the specialist can see "most
  likely yes" vs "most profit" -- the hotel's own data meeting the shared
  patterns, never another hotel's.

Nothing here reads note text: guest profiles come from Module 1, which turns
notes into tags and drops the text (R-PRIV-01). No guest names, emails or
booking-level rows are returned -- only counts.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime

from .intake import build_guest_profile
from .likelihood import POOLED_HISTORY_PATH
from .segments import ALL_SEGMENTS

PARTY_TYPES = ["couple", "family", "solo", "group", "business"]
LEAD_BUCKETS = [(0, 7, "0–7 days"), (8, 14, "8–14 days"), (15, 30, "15–30 days"),
                (31, 60, "31–60 days"), (61, 10_000, "60+ days")]


def _party(segment: str) -> str:
    return segment.split("_")[0]


def _weekday(date_str: str) -> str:
    return datetime.strptime(date_str, "%Y-%m-%d").strftime("%a")


def _catalog(config: dict) -> list[dict]:
    return [
        {
            "perk": p["perk"],
            "short_name": p["short_name"],
            "display_name": p["display_name"],
            "price": p["price"],
            "cost": p["cost"],
            "min_price": p["min_price"],
            "margin": p["price"] - p["cost"],
            "checkable": p["checkable"],
        }
        for p in config["perks"]
    ]


def _plan_stats(plan: dict, config: dict) -> dict:
    """Aggregates from this hotel's own saved weekly plan."""
    rows = list(plan["rows"].values())
    threshold = config["thresholds"]["reasonable_chance_threshold"]
    margins = {p["perk"]: p["price"] - p["cost"] for p in config["perks"]}
    outcomes: Counter = Counter()
    confirmed_profit = 0.0
    offers_by_perk: Counter = Counter()
    expected_by_perk: defaultdict = defaultdict(float)
    source_mix: Counter = Counter()
    removals_by_rule: Counter = Counter()
    flags: Counter = Counter()
    acceptance: Counter = Counter()
    likelihoods = []
    chosen_total = 0.0
    easiest_total = 0.0

    for row in rows:
        outcomes[row.get("outcome", "ready")] += 1
        if row.get("outcome") == "confirmed":
            confirmed_profit += margins.get(row["decision"]["perk"], 0)
        if row["status"] == "unreachable":
            source_mix["unreachable"] += 1
            continue
        for removed in row.get("removed", []) + row.get("not_applicable", []):
            removals_by_rule[removed["rule"]] += 1
        for flag in row.get("flags", []):
            flags[flag] += 1

        decision = row["decision"]
        source_mix[decision["source"]] += 1
        if not decision.get("perk"):
            continue

        perk = decision["perk"]
        offers_by_perk[perk] += 1
        acceptance[(row.get("acceptance") or {}).get("status", "offered")] += 1
        expected = decision.get("expected_profit")
        if expected is None:
            entry = next((p for p in row["eligible"] if p["perk"] == perk), None)
            lk = row["likelihoods"].get(perk)
            expected = (entry["price"] - entry["cost"]) * lk if entry and lk is not None else 0.0
        expected_by_perk[perk] += expected
        chosen_total += expected
        if decision.get("likelihood") is not None:
            likelihoods.append(decision["likelihood"])

        # Counterfactual: what if we had offered the "easiest yes" (highest
        # likelihood) instead of the highest expected profit? Same eligible
        # set, same threshold -- only the objective differs. Bookings the
        # model didn't choose for (segment defaults, overrides) count the same
        # on both sides.
        candidates = [(row["likelihoods"][p["perk"]], (p["price"] - p["cost"]) * row["likelihoods"][p["perk"]])
                      for p in row["eligible"]
                      if p["perk"] in row["likelihoods"] and row["likelihoods"][p["perk"]] >= threshold]
        if decision["source"] == "likelihood_choice" and candidates:
            easiest_total += max(candidates)[1]
        else:
            easiest_total += expected

    offered = sum(offers_by_perk.values())
    flagged_bookings = sum(1 for r in rows if r.get("flags"))
    return {
        "offers": offered,
        "offers_by_perk": dict(offers_by_perk),
        "expected_profit_by_perk": {k: round(v, 2) for k, v in expected_by_perk.items()},
        "total_expected_profit": round(chosen_total, 2),
        "easiest_yes_expected_profit": round(easiest_total, 2),
        "avg_likelihood": round(sum(likelihoods) / len(likelihoods), 4) if likelihoods else None,
        "source_mix": dict(source_mix),
        "removals_by_rule": dict(removals_by_rule),
        "flags": dict(flags),
        "flagged_bookings": flagged_bookings,
        "acceptance": dict(acceptance),
        "outcomes": dict(outcomes),
        "confirmed_profit": round(confirmed_profit, 2),
        "processed": len(rows),
        "total": max(plan.get("run", {}).get("total", 0), len(rows)),
        "live": plan.get("run", {}).get("mode") == "live",
    }


def hotel_overview(hotel_id: str, plan: dict | None) -> dict:
    from .state import HOTELS_DIR, _load_hotel_data  # local import avoids a cycle

    config, bookings = _load_hotel_data(hotel_id)
    availability = json.loads((HOTELS_DIR / hotel_id / "availability.json").read_text())
    profiles = [build_guest_profile(b, config) for b in bookings]

    week_dates = sorted({p["arrival"] for p in profiles} | set(availability))
    arrivals = {d: Counter() for d in week_dates}
    for p in profiles:
        arrivals[p["arrival"]][_party(p["segment"])] += 1

    lead = Counter()
    for p in profiles:
        for lo, hi, label in LEAD_BUCKETS:
            if lo <= p["lead_days"] <= hi:
                lead[label] += 1
                break

    interests = Counter(i for p in profiles if p["checklist"] for i in p["checklist"].get("interests", []))
    review_signals = sum(1 for p in profiles
                         if p["sensitive_flag"] or p["non_english_flag"] or p["returning"] or p["vip"])
    rates = [p["rate"] for p in profiles if p.get("rate")]

    checkable = [p["perk"] for p in config["perks"] if p["checkable"]]
    return {
        "hotel": {
            "hotel_id": config["hotel_id"], "name": config["name"], "city": config["city"],
            "week_start": config.get("run_week_start"), "week_end": config.get("run_week_end"),
        },
        "kpis": {
            "arrivals": len(profiles),
            "reachable": sum(1 for p in profiles if p["email_reachable"]),
            "checklist_answered": sum(1 for p in profiles if p["checklist"]),
            "occasions": sum(1 for p in profiles if p["occasion_tag"]),
            "review_signals": review_signals,
            "room_nights": sum(p["nights"] for p in profiles),
            "avg_rate": round(sum(rates) / len(rates), 2) if rates else None,
        },
        "arrivals_by_day": [
            {"date": d, "weekday": _weekday(d), **{pt: arrivals[d].get(pt, 0) for pt in PARTY_TYPES}}
            for d in week_dates
        ],
        "party_mix": {pt: sum(1 for p in profiles if _party(p["segment"]) == pt) for pt in PARTY_TYPES},
        "segments": dict(Counter(p["segment"] for p in profiles)),
        "channels": dict(Counter(p["channel"] or "unknown" for p in profiles).most_common()),
        "lead_time": [{"label": label, "n": lead.get(label, 0)} for _, _, label in LEAD_BUCKETS],
        "occasion_tags": dict(Counter(p["occasion_tag"] for p in profiles if p["occasion_tag"])),
        "interests": dict(interests.most_common()),
        "traits": {
            "arriving_by": dict(Counter((p["checklist"] or {}).get("arriving_by") or "not answered" for p in profiles).most_common()),
            "rate_plan": dict(Counter(p.get("rate_plan") or "flexible" for p in profiles).most_common()),
            "pets": sum(1 for p in profiles if (p["checklist"] or {}).get("traveling_with_pet") == "yes"),
            "loyalty": sum(1 for p in profiles if p.get("loyalty_member")),
            "returning": sum(1 for p in profiles if p.get("returning")),
            "with_children": sum(1 for p in profiles if p["children"] > 0),
        },
        "catalog": _catalog(config),
        "availability": {
            "dates": sorted(availability),
            "checkable_perks": checkable,
            "cells": {
                d: {"status": rec["status"], "weekday": _weekday(d),
                    "perks": {pk: rec["perks"].get(pk) for pk in checkable}}
                for d, rec in sorted(availability.items())
            },
        },
        "plan": _plan_stats(plan, config) if plan else None,
    }


def network_trends(hotel_id: str) -> dict:
    """Pooled, anonymized patterns from the historical pooled acceptance
    history -- the same data the likelihood model learns from. Rows carry
    only segment/perk/context/offered/accepted -- no hotel or guest
    identifiers -- and we return only aggregates of them (R-PRIV-02)."""
    from .state import _load_hotel_data

    pooled = json.loads(POOLED_HISTORY_PATH.read_text())
    config, _ = _load_hotel_data(hotel_id)
    margins = {p["perk"]: p["price"] - p["cost"] for p in config["perks"]}
    perks = [p["perk"] for p in config["perks"]]

    by_perk: defaultdict = defaultdict(lambda: [0, 0])
    by_segment: defaultdict = defaultdict(lambda: [0, 0])
    by_signal: defaultdict = defaultdict(lambda: [0, 0, 0, 0])  # perk -> [off, acc] without, [off, acc] with
    budget_split: defaultdict = defaultdict(lambda: [0, 0, 0, 0])
    cells: dict = {}
    for r in pooled:
        by_perk[r["perk"]][0] += r["offered"]
        by_perk[r["perk"]][1] += r["accepted"]
        by_segment[r["segment"]][0] += r["offered"]
        by_segment[r["segment"]][1] += r["accepted"]
        i = 2 if r.get("signal") else 0
        by_signal[r["perk"]][i] += r["offered"]
        by_signal[r["perk"]][i + 1] += r["accepted"]
        j = 2 if r.get("budget") else 0
        budget_split[r["perk"]][j] += r["offered"]
        budget_split[r["perk"]][j + 1] += r["accepted"]
        c = cells.setdefault(r["segment"], {}).setdefault(r["perk"], {"offered": 0, "accepted": 0})
        c["offered"] += r["offered"]
        c["accepted"] += r["accepted"]
    for seg_cells in cells.values():
        for c in seg_cells.values():
            c["rate"] = round(c["accepted"] / c["offered"], 4) if c["offered"] else None

    segments = [s for s in ALL_SEGMENTS if s in cells]
    picks = []
    for seg in segments:
        options = [(perk, c["rate"]) for perk, c in cells[seg].items() if c["rate"] is not None and perk in margins]
        if not options:
            continue
        likely = max(options, key=lambda o: o[1])
        profit = max(options, key=lambda o: o[1] * margins[o[0]])
        picks.append({
            "segment": seg,
            "most_likely": {"perk": likely[0], "rate": likely[1],
                            "expected_profit": round(likely[1] * margins[likely[0]], 2)},
            "most_profit": {"perk": profit[0], "rate": profit[1],
                            "expected_profit": round(profit[1] * margins[profit[0]], 2)},
        })

    total_offered = sum(r["offered"] for r in pooled)
    total_accepted = sum(r["accepted"] for r in pooled)
    return {
        "source": "pooled_anonymized_acceptance_history",
        "totals": {
            "offered": total_offered,
            "accepted": total_accepted,
            "rate": round(total_accepted / total_offered, 4) if total_offered else None,
            "segments": len(segments),
            "perks": len(by_perk),
        },
        "perks": perks,
        "segments": segments,
        "by_perk": [{"perk": k, "offered": v[0], "accepted": v[1], "rate": round(v[1] / v[0], 4)}
                    for k, v in by_perk.items() if v[0]],
        "by_segment": [{"segment": k, "offered": v[0], "accepted": v[1], "rate": round(v[1] / v[0], 4)}
                       for k, v in by_segment.items() if v[0]],
        "heatmap": cells,
        "picks": picks,
        "signal_lift": [
            {"perk": k, "rate_without": round(v[1] / v[0], 4), "rate_with": round(v[3] / v[2], 4)}
            for k, v in by_signal.items() if v[0] and v[2]
        ],
        "budget_effect": [
            {"perk": k, "rate_flexible": round(v[1] / v[0], 4), "rate_budget": round(v[3] / v[2], 4)}
            for k, v in budget_split.items() if v[0] and v[2]
        ],
        "your_margins": margins,
    }
