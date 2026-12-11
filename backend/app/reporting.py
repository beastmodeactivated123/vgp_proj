"""Module 10: Logging and reporting (B4a step 11).

Two outputs from spec B3:
- Pilot and trace log: one CSV row per event (offer, check, acceptance,
  refund reason, time entry), for our team's testing and the Trace.
- GM report: test group vs comparison group, on the four goals from Part A /
  B7, with the success rule set before the pilot: the tool succeeds only if
  all four goals are met.

Privacy: log rows carry the booking ID, group and channel, never the guest's
name, email or note text (R-PRIV-01). Each hotel's log lives in its own
state file and its report reads only that hotel (R-PRIV-02).
"""
from __future__ import annotations

import csv
import io
from collections import Counter, defaultdict
from datetime import datetime, timezone

from .groups import GROUP_COMPARISON, GROUP_TEST, GROUP_UNASSIGNED

LOG_COLUMNS = ["timestamp", "hotel", "booking_id", "group", "channel", "event", "perk", "status", "rule",
               "seconds", "minutes", "detail"]

# Targets from Part A / B7. Fixed before the pilot.
ACCEPTANCE_LIFT_TARGET = 0.35      # at least 35% higher than comparison (primary)
PROFIT_FLOOR = -0.10               # fail if more than 10% lower (minimum)
PROFIT_AIM = 0.35                  # aim for 35% higher
TIME_AIM = -0.50                   # aim for 50% less time per booking (must-pass: no more)


def log_event(state: dict, event: str, row: dict | None = None, **fields) -> None:
    """Append one event. Only IDs, codes and numbers, never guest text."""
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hotel": state.get("hotel_id"),
        "booking_id": row["booking_id"] if row else fields.pop("booking_id", ""),
        "group": (row.get("group") if row else fields.pop("group", "")) or "",
        "channel": ((row.get("profile") or {}).get("channel") if row else fields.pop("channel", "")) or "",
        "event": event,
    }
    entry.update({k: v for k, v in fields.items() if k in LOG_COLUMNS})
    state.setdefault("log", []).append(entry)


def log_csv(state: dict) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=LOG_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    for entry in state.get("log", []):
        writer.writerow({c: entry.get(c, "") for c in LOG_COLUMNS})
    return out.getvalue()


def _lift(test: float | None, control: float | None) -> float | None:
    if test is None or control in (None, 0):
        return None
    return round((test - control) / control, 4)


def _group_stats(rows: list[dict], margins: dict, checkable: set) -> dict:
    """Primary metric counts every reachable booking in the group, including
    no-offer bookings (B7). Profit counts only confirmed perks that were not
    refunded (R-OPS-03)."""
    bookings = [r for r in rows if r["status"] != "unreachable"]
    n = len(bookings)
    confirmed = [r for r in bookings if (r.get("acceptance") or {}).get("status") == "confirmed"]
    refunded = [r for r in bookings if (r.get("acceptance") or {}).get("status") == "refunded"]
    profit = sum(margins.get(r["decision"]["perk"], 0) for r in confirmed)
    oversold = [r for r in refunded
                if r["acceptance"]["refund"]["reason"] == "already_full" and r["decision"]["perk"] in checkable]
    offered = [r for r in bookings if (r.get("decision") or {}).get("perk")]
    accepted = [r for r in bookings if (r.get("acceptance") or {}).get("status") not in (None, "declined")]
    status_counts = Counter((r.get("acceptance") or {}).get("status", "no_response") for r in offered)
    return {
        "bookings": n,
        "offers": len(offered),
        "no_offer": n - len(offered),
        "accepted_clicks": len(accepted),
        "confirmed": len(confirmed),
        "refunded": len(refunded),
        "acceptance_rate": round(len(confirmed) / n, 4) if n else None,
        "perk_profit": round(profit, 2),
        "profit_per_booking": round(profit / n, 2) if n else None,
        "oversold_already_full": len(oversold),
        "stale_offers": status_counts.get("unavailable", 0),
        "requests_pending": status_counts.get("request_pending", 0),
        "requests_expired": status_counts.get("declined_expired", 0),
    }


def _time_stats(entries: list[dict], group: str, warmup_weeks: int) -> dict:
    """Specialist send time plus staff confirmation time, per booking, after
    the warm-up weeks (B7: weeks 3 to 12)."""
    counted = [e for e in entries if e["group"] == group and int(e.get("pilot_week") or 1) > warmup_weeks]
    minutes = sum(float(e["minutes"]) for e in counted)
    bookings = sum(int(e["bookings"]) for e in counted if e.get("kind") == "send")
    return {"entries": len(counted), "minutes": round(minutes, 2), "bookings": bookings,
            "minutes_per_booking": round(minutes / bookings, 3) if bookings else None}


def _goal(goal_id: str, name: str, kind: str, passed: bool | None, value, target: str, detail: str) -> dict:
    return {"id": goal_id, "name": name, "kind": kind,
            "status": "not_enough_data" if passed is None else ("pass" if passed else "fail"),
            "value": value, "target": target, "detail": detail}


def gm_report(state: dict | None, config: dict) -> dict:
    hotel = {"hotel_id": config["hotel_id"], "name": config["name"]}
    if not state or not state.get("rows"):
        return {"hotel": hotel, "pilot": False, "message": "Run the weekly plan first."}
    rows = list(state["rows"].values())
    pilot = bool((state.get("pilot") or {}).get("enabled"))
    margins = {p["perk"]: p["price"] - p["cost"] for p in config["perks"]}
    checkable = {p["perk"] for p in config["perks"] if p["checkable"]}
    pilot_cfg = config.get("pilot") or {}
    warmup = int(pilot_cfg.get("warmup_weeks", 2))

    by_group: dict = defaultdict(list)
    for r in rows:
        by_group[r.get("group") or "none"].append(r)

    test = _group_stats(by_group.get(GROUP_TEST, []), margins, checkable)
    control = _group_stats(by_group.get(GROUP_COMPARISON, []), margins, checkable)
    time_entries = state.get("time_entries", [])
    t_test = _time_stats(time_entries, GROUP_TEST, warmup)
    t_control = _time_stats(time_entries, GROUP_COMPARISON, warmup)

    acc_lift = _lift(test["acceptance_rate"], control["acceptance_rate"])
    profit_lift = _lift(test["profit_per_booking"], control["profit_per_booking"])
    time_change = _lift(t_test["minutes_per_booking"], t_control["minutes_per_booking"])
    responded = test["confirmed"] + test["refunded"] + test["stale_offers"] + test["requests_expired"]

    goals = [
        _goal("G1", "More guests accept", "primary",
              None if acc_lift is None else acc_lift >= ACCEPTANCE_LIFT_TARGET, acc_lift,
              "at least +35% vs comparison",
              "Share of reachable bookings with a staff-confirmed perk; no-offer bookings stay in the count."),
        _goal("G2", "No undeliverable offers", "must-pass",
              None if responded == 0 else test["oversold_already_full"] == 0, test["oversold_already_full"],
              "zero", "Staff refunds marked 'already full' on perks the tool can check (test group)."),
        _goal("G3", "Profitable perks", "minimum",
              None if profit_lift is None else profit_lift >= PROFIT_FLOOR, profit_lift,
              "no more than 10% lower; aim +35%",
              "Perk profit per booking (price minus agreed cost), confirmed and not refunded."),
        _goal("G4", "Faster weekly send", "must-pass",
              None if time_change is None else time_change <= 0, time_change,
              "no higher than comparison; aim -50%",
              f"Specialist send time plus staff confirmation time per booking, weeks {warmup + 1}+ only."),
    ]
    if not pilot:
        overall = "not_a_pilot"
    elif any(g["status"] == "fail" for g in goals):
        overall = "fail"
    elif all(g["status"] == "pass" for g in goals):
        overall = "pass"
    else:
        overall = "not_enough_data"

    tested = [r for r in by_group.get(GROUP_TEST, []) if r["status"] != "unreachable"]
    sources = Counter((r.get("decision") or {}).get("source") for r in tested)
    by_checklist = {}
    for label, sel in (("answered", lambda r: r["profile"].get("checklist")),
                       ("skipped", lambda r: not r["profile"].get("checklist"))):
        grp = [r for r in tested if sel(r)]
        ok = sum(1 for r in grp if (r.get("acceptance") or {}).get("status") == "confirmed")
        by_checklist[label] = {"bookings": len(grp), "acceptance_rate": round(ok / len(grp), 4) if grp else None}

    failures = [r for r in rows if r.get("group") == GROUP_UNASSIGNED]
    staff_hours = [e for e in time_entries if e.get("kind") == "staff_confirm"]
    return {
        "hotel": hotel,
        "pilot": pilot,
        "overall": overall,
        "success_rule": "The tool succeeds only if all four goals are met.",
        "goals": goals,
        "groups": {"test": test, "comparison": control},
        "time": {"test": t_test, "comparison": t_control, "warmup_weeks": warmup},
        "assignment_failures": {"count": len(failures),
                                "by_channel": dict(Counter(r["profile"].get("channel") or "unknown" for r in failures)),
                                "rule": "R-ETH-05"},
        "monitoring": {
            "stale_offers": test["stale_offers"],
            "refunds": test["refunded"],
            "requests_pending": test["requests_pending"],
            "requests_expired": test["requests_expired"],
            "flagged": sum(1 for r in rows if r.get("flags")),
            "flagged_unreviewed": sum(1 for r in rows if r.get("flags") and not (r.get("review") or {}).get("approved")),
            "no_offer_share": round(sources.get("no_offer", 0) / len(tested), 4) if tested else None,
            "segment_default_share": round(sources.get("segment_default", 0) / len(tested), 4) if tested else None,
            "acceptance_by_checklist": by_checklist,
            "staff_confirm_minutes": round(sum(float(e["minutes"]) for e in staff_hours), 2),
            "pre_arrival_profit_test": test["perk_profit"],
        },
        "caveat": ("Made-up data: this shows the pipeline follows its rules and handles failures. "
                   "Only a real pilot can show whether guests accept more (B8)."),
    }
