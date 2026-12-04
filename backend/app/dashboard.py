"""Dashboard data for the specialist's Overview page (modules 9 and 10's
"simple dashboard").

`hotel_overview(hotel_id)` reads ONLY that hotel's own folder (bookings,
config, availability) plus that hotel's own saved plan, if one was run, so no
hotel ever sees another hotel's data (R-PRIV-02). The pooled acceptance
history is never read here: it is used only to train the likelihood model
(spec B2).

Nothing here reads note text: guest profiles come from Module 1, which turns
notes into tags and drops the text (R-PRIV-01). No guest names, emails or
booking-level rows are returned -- only counts.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime

from .intake import build_guest_profile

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
    pending_profit = 0.0
    pending_count = 0
    accepted_by_perk: dict = {}
    model_ranked_offers = 0  # offers where profit-ranking and "most likely yes" could differ
    changed_by_profit = 0    # ...and where they actually picked different perks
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
        # Profit counts only once a perk is confirmed. A request-only perk the
        # guest accepted waits for staff and isn't added until they confirm
        # (R-OPS-03); it's shown separately as "awaiting staff".
        if row.get("outcome") in ("confirmed", "pending"):
            perk_id = row["decision"]["perk"]
            bucket = accepted_by_perk.setdefault(perk_id, {"confirmed": 0, "confirmed_profit": 0.0,
                                                           "pending": 0, "pending_profit": 0.0, "margin": margins.get(perk_id, 0)})
            if row["outcome"] == "confirmed":
                confirmed_profit += margins.get(perk_id, 0)
                bucket["confirmed"] += 1
                bucket["confirmed_profit"] += margins.get(perk_id, 0)
            else:
                pending_profit += margins.get(perk_id, 0)
                pending_count += 1
                bucket["pending"] += 1
                bucket["pending_profit"] += margins.get(perk_id, 0)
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
            model_ranked_offers += 1
            likeliest = max((row["likelihoods"][p["perk"]], p["perk"]) for p in row["eligible"]
                            if p["perk"] in row["likelihoods"] and row["likelihoods"][p["perk"]] >= threshold)[1]
            if likeliest != perk:
                changed_by_profit += 1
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
        "pending_profit": round(pending_profit, 2),
        "pending_count": pending_count,
        "accepted_by_perk": {k: {**v, "confirmed_profit": round(v["confirmed_profit"], 2),
                                 "pending_profit": round(v["pending_profit"], 2)} for k, v in accepted_by_perk.items()},
        "model_ranked_offers": model_ranked_offers,
        "changed_by_profit": changed_by_profit,
        "processed": len(rows),
        # Bookings queued for the run plus every guest added live.
        "total": max(plan.get("run", {}).get("total", 0) + sum(1 for r in rows if r.get("added_live")), len(rows)),
        "live": plan.get("run", {}).get("mode") == "live",
    }


def hotel_overview(hotel_id: str, plan: dict | None) -> dict:
    from .state import HOTELS_DIR, _load_hotel_data  # local import avoids a cycle

    config, bookings = _load_hotel_data(hotel_id)
    availability = json.loads((HOTELS_DIR / hotel_id / "availability.json").read_text())
    # This week's arrivals = the booking system export plus every guest added
    # live in the demo, so each added guest moves every count on the page.
    added = [row["raw_booking"] for row in (plan or {}).get("rows", {}).values() if row.get("added_live")]
    profiles = [build_guest_profile(b, config) for b in bookings + added]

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
                         if p["sensitive_flag"] or p["non_english_flag"] or p["injection_flag"] or p["vulgar_flag"]
                         or p["returning"] or p["vip"])
    rates = [p["rate"] for p in profiles if p.get("rate")]

    checkable = [p["perk"] for p in config["perks"] if p["checkable"]]
    return {
        "hotel": {
            "hotel_id": config["hotel_id"], "name": config["name"], "city": config["city"],
            "week_start": config.get("run_week_start"), "week_end": config.get("run_week_end"),
        },
        "kpis": {
            "arrivals": len(profiles),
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

