"""Live, guest-by-guest run support for the demo (modules 6-9 glue).

Everything here is presentation and simulation around decisions the rules
already made -- nothing in this file chooses a perk, sets a price, or decides
availability:

- `outcome_of(row)` classifies where a booking ended up.
- `build_timeline(row, config)` turns a booking's rule results into short,
  factual steps for the specialist (R-UX-03), each tagged with its rule ID.
  It is derived from the row's stored fields, so it always matches them.
- `simulated_guest_accepts(...)` is a DEMO-ONLY stand-in for a real guest's
  click: a seeded draw against the model's own likelihood for the offered
  perk. Real guests click a link in the email (B2 "Guest acceptance").
"""
from __future__ import annotations

import random
from datetime import date

from .segments import WEEKEND_ARRIVAL_WEEKDAYS

SEGMENT_NAMES = {
    "couple": "Couple", "family": "Family", "solo": "Solo traveler", "group": "Group", "business": "Business traveler",
}
FLAG_TEXT = {
    "sensitive_note": "sensitive note (R-ETH-01)",
    "non_english_note": "note not in English (R-ETH-06)",
    "injection_attempt": "note tries to give the system instructions (R-ETH-07)",
    "vulgar_note": "vulgar language in the note (R-ETH-07)",
    "returning_guest": "returning guest",
    "vip_guest": "VIP guest",
    "high_price_perk": "high-price perk",
}

OUTCOMES = ("unreachable", "no_offer", "held", "ready", "sent", "confirmed", "declined", "sold_out", "pending", "expired",
            "refunded")

GROUP_TEXT = {"comparison": "comparison group (pilot)", "unassigned": "group assignment failed (pilot)"}


def outcome_of(row: dict) -> str:
    if row["status"] == "unreachable":
        return "unreachable"
    decision = row["decision"] or {}
    if not decision.get("perk"):
        return "no_offer"
    acceptance = row.get("acceptance")
    if acceptance:
        return {
            "confirmed": "confirmed", "unavailable": "sold_out", "request_pending": "pending",
            "declined_expired": "expired", "declined": "declined", "refunded": "refunded",
        }.get(acceptance["status"], "sent")
    if row.get("email") and not row["email"].get("error"):
        return "sent"
    if row.get("flags") and not (row.get("review") or {}).get("approved"):
        return "held"
    return "ready"


def simulated_guest_accepts(hotel_id: str, row: dict) -> bool:
    """Demo-only: seeded per booking, so a rehearsal matches the live demo.
    The simulated guest answers from the made-up guest behaviour, not from the
    model's own guess, so the model has something real to learn (R-OPS-07)."""
    from .guest_sim import true_acceptance
    perk = row["decision"]["perk"]
    p = true_acceptance(row["profile"], perk)
    return random.Random(f"{hotel_id}:{row['booking_id']}:{perk}").random() < p


def _perk_names(config: dict) -> dict:
    return {p["perk"]: p["short_name"] for p in config["perks"]}


def _money(v) -> str:
    return f"${v:,.2f}".replace(".00", "")


def _stay_line(profile: dict) -> str:
    seg = profile["segment"]
    party = SEGMENT_NAMES.get(seg.split("_")[0], seg)
    d = date.fromisoformat(profile["arrival"])
    timing = "" if seg == "business" else (" · weekend" if d.weekday() in WEEKEND_ARRIVAL_WEEKDAYS else " · weekday")
    nights = profile["nights"]
    return f"{party}{timing}, {nights} night{'s' if nights != 1 else ''}, arrives {d.strftime('%a %b')} {d.day}"


def build_timeline(row: dict, config: dict) -> list[dict]:
    names = _perk_names(config)
    profile = row["profile"]
    steps: list[dict] = []

    def add(key, title, status, detail, rule=None):
        steps.append({"key": key, "title": title, "status": status, "detail": detail, "rule": rule})

    def skip_rest(keys_titles, why):
        for key, title in keys_titles:
            add(key, title, "skip", why)

    REMAINING = [("fit", "Check what fits"), ("availability", "Check availability"), ("likelihood", "Estimate likelihood"),
                 ("choose", "Choose the perk"), ("review", "Review check"), ("email", "Send the email"),
                 ("response", "Guest response"), ("confirm", "Confirm and charge")]

    # 1. Intake (module 1) -- notes become tags only (R-PRIV-01).
    note_bits = []
    if profile.get("occasion_tag"):
        note_bits.append(f"note tagged '{profile['occasion_tag'].replace('_', ' ')}'")
    if profile.get("sensitive_flag"):
        note_bits.append("note flagged sensitive")
    if profile.get("non_english_flag"):
        note_bits.append("note not in English, flagged")
    if profile.get("injection_flag"):
        note_bits.append("note tries to instruct the system: ignored as data, flagged")
    if profile.get("vulgar_flag"):
        note_bits.append("vulgar language in note, flagged")
    note_alert = profile.get("injection_flag") or profile.get("vulgar_flag")
    checklist = profile.get("checklist")
    note_bits.append("checklist answered" if checklist else "checklist skipped")
    if row["status"] == "unreachable":
        add("intake", "Read the booking", "fail", f"{_stay_line(profile)}. No reachable email, so skipped and logged.", "B2")
        skip_rest(REMAINING, "Not reached: guest can't be emailed.")
        return steps
    add("intake", "Read the booking", "warn" if note_alert else "ok", f"{_stay_line(profile)}; {', '.join(note_bits)}.",
        "R-ETH-07" if note_alert else "R-PRIV-01")

    # Pilot only (Module 2): the comparison group gets the hotel's usual perk,
    # so the tool's own steps don't run for it (R-ETH-05).
    group = row.get("group")
    if group:
        add("group", "Pilot group", "info" if group != "test" else "ok",
            {"test": "Test group: the tool chooses the perk.",
             "comparison": "Comparison group: gets the hotel's usual perk, for a fair test.",
             "unassigned": "Assignment failed: gets the hotel's usual perk and is left out of both groups' results."}[group],
            "R-ETH-05")
    if group in GROUP_TEXT:
        decision = row["decision"] or {}
        perk = decision.get("perk")
        entry = next((p for p in (row.get("eligible") or []) if p["perk"] == perk), {})
        for key, title in REMAINING[:3]:
            add(key, title, "skip", f"Not run: {GROUP_TEXT[group]}.")
        if not perk:
            add("choose", "Choose the perk", "fail", decision.get("reason") or "No offer.", "R-OPS-02")
            skip_rest(REMAINING[4:], "Not reached: no offer to send.")
            return steps
        add("choose", "Choose the perk", "info",
            f"Hotel's usual offer: {names.get(perk, perk)} at {_money(entry.get('price', 0))}.", "R-ETH-05")
        return _after_choice(row, config, steps, add, skip_rest, REMAINING, names, entry)

    # 2. Fit (R-OPS-06)
    na = row.get("not_applicable") or []
    if na:
        shown = ", ".join(names.get(n["perk"], n["perk"]) for n in na[:4]) + ("…" if len(na) > 4 else "")
        add("fit", "Check what fits", "info", f"{len(na)} perk{'s' if len(na) != 1 else ''} don't fit this booking: {shown}.", "R-OPS-06")
    else:
        add("fit", "Check what fits", "ok", "Every perk fits this booking.", "R-OPS-06")

    # 3. Availability (module 3)
    removed = row.get("removed") or []
    eligible = row.get("eligible") or []
    request_only = [p for p in eligible if p["status"] == "request_only"]
    bits = []
    if removed:
        bits.append("full: " + ", ".join(names.get(r["perk"], r["perk"]) for r in removed))
    bits.append(f"{len(eligible)} eligible")
    if request_only:
        bits.append(f"{len(request_only)} request-only")
    add("availability", "Check availability", "warn" if removed else "ok", "; ".join(bits) + ".", "R-OPS-01")

    # 4. Likelihood (module 4, pooled anonymized history)
    lk = row.get("likelihoods") or {}
    if lk:
        top = sorted(lk.items(), key=lambda kv: kv[1], reverse=True)[:3]
        add("likelihood", "Estimate likelihood", "ok",
            "Best odds: " + ", ".join(f"{names.get(p, p)} {v:.0%}" for p, v in top) + ".", "Module 4")
    else:
        add("likelihood", "Estimate likelihood", "skip", "No eligible perks to score.")

    # 5. Choice (module 5)
    decision = row["decision"] or {}
    source = decision.get("source")
    if not decision.get("perk"):
        add("choose", "Choose the perk", "fail", decision.get("reason") or "No offer.", "R-OPS-04")
        skip_rest(REMAINING[4:], "Not reached: no offer to send.")
        return steps
    perk = decision["perk"]
    entry = next((p for p in eligible if p["perk"] == perk), {})
    if source == "segment_default":
        add("choose", "Choose the perk", "info",
            f"Too little information to personalize, so the segment default: {names.get(perk, perk)} at {_money(entry.get('price', 0))}.", "R-OPS-04")
    elif source == "specialist_override":
        add("choose", "Choose the perk", "info", f"Specialist chose {names.get(perk, perk)} during review.", "R-OPS-04")
    else:
        add("choose", "Choose the perk", "ok",
            f"{names.get(perk, perk).capitalize()}: {_money(decision['profit'])} profit × {decision['likelihood']:.0%} "
            f"= {_money(decision['expected_profit'])} expected, the best of {len(eligible)}.", "R-OPS-04")

    return _after_choice(row, config, steps, add, skip_rest, REMAINING, names, entry)


def _after_choice(row, config, steps, add, skip_rest, REMAINING, names, entry):
    # 6. Review (module 7)
    flags = row.get("flags") or []
    approved = (row.get("review") or {}).get("approved")
    if flags and not approved:
        add("review", "Review check", "warn",
            "Held for your review: " + ", ".join(FLAG_TEXT.get(f, f) for f in flags) + ".", "R-ETH-01")
        skip_rest(REMAINING[5:], "Waiting for the specialist.")
        return steps
    if flags:
        add("review", "Review check", "ok", "Flagged, then approved by the specialist.", "R-ETH-01")
    else:
        add("review", "Review check", "ok", "No flags; no review needed.", "R-ETH-01")

    # 7. Email (module 8) -- the specialist's template, blanks filled by a rule.
    email = row.get("email")
    if not email:
        add("email", "Send the email", "skip", "Ready to send.")
        skip_rest(REMAINING[6:], "Not sent yet.")
        return steps
    if email.get("error"):
        add("email", "Send the email", "fail", email["error"], "R-UX-01")
        skip_rest(REMAINING[6:], "Not sent.")
        return steps
    add("email", "Send the email", "ok", "Template filled and sent; text not written by the model.", "R-UX-01")

    # 8. Guest response (simulated for the demo)
    acceptance = row.get("acceptance")
    if not acceptance:
        add("response", "Guest response", "skip", "Waiting for the guest.")
        skip_rest(REMAINING[7:], "Not reached yet.")
        return steps
    if acceptance["status"] == "declined":
        add("response", "Guest response", "fail", "Guest declined the offer. Nothing charged.", "R-OPS-03")
        skip_rest(REMAINING[7:], "Not reached: the guest said no.")
        return steps
    add("response", "Guest response", "ok", "Guest accepted the offer.", None)

    # 9. Confirm (module 9)
    status = acceptance["status"]
    if status == "confirmed":
        add("confirm", "Confirm and charge", "ok",
            f"Re-checked live and confirmed; charged {_money(entry.get('price') or acceptance.get('amount') or 0)}.", "R-OPS-03")
    elif status == "unavailable":
        add("confirm", "Confirm and charge", "fail", "Sold out by the time the guest clicked. Not confirmed, not charged.", "R-OPS-01")
    elif status == "request_pending":
        hours = config["thresholds"]["request_confirmation_window_hours"]
        if acceptance.get("check_timed_out"):
            add("confirm", "Confirm and charge", "warn",
                f"Live check took over {config['thresholds'].get('availability_check_timeout_seconds', 5)}s, so treated as "
                f"request-only: staff must confirm within {hours}h. Not charged yet.", "R-PERF-02")
        else:
            add("confirm", "Confirm and charge", "warn", f"Request-only: staff must confirm within {hours}h. Not charged yet.", "R-OPS-03")
    elif status == "declined_expired":
        add("confirm", "Confirm and charge", "fail", "Staff couldn't confirm in time. Declined automatically, not charged.", "R-OPS-03")
    elif status == "refunded":
        reason = (acceptance.get("refund") or {}).get("reason", "other").replace("_", " ")
        add("confirm", "Confirm and charge", "fail", f"Confirmed, then refunded by staff (reason: {reason}).",
            "R-OPS-05" if reason == "already full" else "R-OPS-03")
    return steps
