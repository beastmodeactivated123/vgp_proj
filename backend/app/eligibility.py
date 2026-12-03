"""Module 3: Availability and eligibility (B4a steps 4, 5).

Joins a guest profile with the hotel's perk catalog and the live/send-time
availability snapshot. Produces, per booking, the same shape as spec B6's
mini examples: an eligible perk list (price, cost, min_price, checkable,
status, and -- only when the perk was actually checked -- open) plus a
removed list naming which rule dropped each excluded perk and why.

This module only ever reports facts; it never decides likelihood or final
choice (that's modules 4 and 5). R-OPS-01, R-OPS-02, R-PERF-02.
"""
from __future__ import annotations

from .perk_fit import perk_fits

STATUS_AVAILABLE = "available"
STATUS_FULL = "full"
STATUS_REQUEST_ONLY = "request_only"


def check_perk_availability(
    perk_catalog_entry: dict, availability_record: dict | None, forced_request_only: set | None = None
) -> dict:
    """Return {status, open?} for one perk on one date.

    `availability_record` is the {"status": "normal"|"down", "perks": {...}}
    entry for the stay date, or None if we have no availability data at all
    for that date. Either case -- a "down" system (R-PERF-02's 5-second
    check timing out) or missing data -- is handled the same way as a
    catalog perk that was never checkable to begin with: request-only.

    `forced_request_only` is R-OPS-05: a perk with more "already full"
    errors this week than the hotel's onboarding limit is treated as
    request-only regardless of what the catalog says, until its
    availability data is fixed.
    """
    perk_id = perk_catalog_entry["perk"]
    if not perk_catalog_entry["checkable"] or (forced_request_only and perk_id in forced_request_only):
        return {"status": STATUS_REQUEST_ONLY}

    if availability_record is None or availability_record.get("status") == "down":
        return {"status": STATUS_REQUEST_ONLY}

    slots_open = availability_record.get("perks", {}).get(perk_id)
    if slots_open is None:
        # No reading for this perk at all = it couldn't be checked, which
        # R-OPS-01 says means request-only (not "full").
        return {"status": STATUS_REQUEST_ONLY}
    if slots_open > 0:
        return {"status": STATUS_AVAILABLE, "open": True}
    return {"status": STATUS_FULL, "open": False}


def eligible_perks_for_booking(
    profile: dict, hotel_config: dict, availability_by_date: dict, forced_request_only: set | None = None
) -> dict:
    """Returns {"eligible": [...], "removed": [...], "not_applicable": [...]}.

    `not_applicable` (R-OPS-06) lists perks the guest couldn't use -- e.g.
    parking for a guest not arriving by car. Kept apart from `removed`, which
    stays exactly the spec's availability/price removals (R-OPS-01/02).

    Each eligible entry carries perk, price, cost, min_price, checkable,
    status, and open (when checked) -- everything module 5 needs, and
    everything shown in spec B6 Example 1's "perks" input array.
    """
    stay_date = profile["arrival"]
    availability_record = availability_by_date.get(stay_date)

    eligible = []
    removed = []
    not_applicable = []

    for entry in hotel_config["perks"]:
        fits, why_not = perk_fits(profile, entry)
        if not fits:
            not_applicable.append({"perk": entry["perk"], "rule": "R-OPS-06", "why": why_not})
            continue

        availability_result = check_perk_availability(entry, availability_record, forced_request_only)
        status = availability_result["status"]

        if status == STATUS_FULL:
            removed.append({
                "perk": entry["perk"],
                "rule": "R-OPS-01",
                "why": f"full on {stay_date}",
            })
            continue

        if entry["price"] < entry["min_price"]:
            # Defensive check for R-OPS-02; the catalog should never allow
            # this, but the rule is enforced in code regardless of setup data.
            removed.append({
                "perk": entry["perk"],
                "rule": "R-OPS-02",
                "why": "priced below the hotel's minimum price",
            })
            continue

        eligible.append({
            "perk": entry["perk"],
            "display_name": entry["display_name"],
            "short_name": entry["short_name"],
            "price": entry["price"],
            "cost": entry["cost"],
            "min_price": entry["min_price"],
            "checkable": entry["checkable"],
            "status": status,
            **({"open": availability_result["open"]} if "open" in availability_result else {}),
        })

    return {"booking_id": profile["booking_id"], "eligible": eligible, "removed": removed,
            "not_applicable": not_applicable}
