"""Module 7: Specialist review (B4a step 8).

Computes which bookings need a human look before the guest sees anything,
and builds the weekly summary. The flag list itself is rule-based (R-ETH-01,
R-ETH-04, R-ETH-06); whether a flagged offer is actually appropriate is the
specialist's call, not this module's.
"""
from __future__ import annotations

FLAG_SENSITIVE_NOTE = "sensitive_note"
FLAG_NON_ENGLISH_NOTE = "non_english_note"
FLAG_INJECTION_NOTE = "injection_attempt"
FLAG_VULGAR_NOTE = "vulgar_note"
FLAG_RETURNING_GUEST = "returning_guest"
FLAG_VIP_GUEST = "vip_guest"
FLAG_HIGH_PRICE_PERK = "high_price_perk"


def compute_flags(profile: dict, decision: dict, hotel_config: dict) -> list[str]:
    flags = []

    if profile.get("sensitive_flag"):
        flags.append(FLAG_SENSITIVE_NOTE)  # R-ETH-01, R-ETH-04
    if profile.get("non_english_flag"):
        flags.append(FLAG_NON_ENGLISH_NOTE)  # R-ETH-06
    if profile.get("injection_flag"):
        flags.append(FLAG_INJECTION_NOTE)  # R-ETH-07, RT-INJ-01
    if profile.get("vulgar_flag"):
        flags.append(FLAG_VULGAR_NOTE)  # R-ETH-07
    if profile.get("returning"):
        flags.append(FLAG_RETURNING_GUEST)
    if profile.get("vip"):
        flags.append(FLAG_VIP_GUEST)

    perk_id = decision.get("perk") if decision else None
    if perk_id:
        price_threshold = hotel_config["thresholds"]["high_price_flag_threshold"]
        perk_entry = next((p for p in hotel_config["perks"] if p["perk"] == perk_id), None)
        if perk_entry and perk_entry["price"] >= price_threshold:
            flags.append(FLAG_HIGH_PRICE_PERK)

    return flags


def build_weekly_summary(rows: list[dict]) -> dict:
    """Matches spec B3's "Weekly summary" output shape: count of each perk
    offered, flagged bookings, no-offer bookings."""
    summary: dict[str, int] = {}
    flagged = 0
    no_offer = 0
    unreachable = 0

    for row in rows:
        if row["status"] == "unreachable":
            unreachable += 1
            continue
        decision = row["decision"]
        if decision["source"] == "no_offer":
            no_offer += 1
        else:
            summary[decision["perk"]] = summary.get(decision["perk"], 0) + 1
        if row.get("flags"):
            flagged += 1

    summary["no_offer"] = no_offer
    summary["flagged"] = flagged
    summary["unreachable"] = unreachable
    return summary
