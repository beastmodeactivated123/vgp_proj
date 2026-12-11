"""Module 2: Group assignment, pilot only (B4a step 2, R-ETH-05).

During the 12-week pilot each hotel's bookings are split at random into a
test group (the tool picks the perk) and a comparison group (the hotel's
usual single perk). The split is the only thing that makes the GM report's
comparison fair, so it is a fixed rule:

- Random within each hotel: the draw is seeded by the pilot seed, the hotel
  and the booking ID, so a rerun gives the same split and nothing else about
  the guest is read. No type of booking can be kept out of the test group,
  because no booking detail enters the draw at all (R-ETH-05).
- If assignment fails for a booking, it gets the hotel's usual email and is
  left out of both groups' results. Failures are logged with the booking
  channel, so we can check whether they hit some kinds of booking more.
"""
from __future__ import annotations

import random

GROUP_TEST = "test"
GROUP_COMPARISON = "comparison"
GROUP_UNASSIGNED = "unassigned"

SOURCE_COMPARISON = "comparison_usual"
SOURCE_UNASSIGNED = "assignment_failed_usual"


def assign_group(hotel_id: str, booking: dict, pilot_config: dict) -> dict:
    """Returns {"group": test|comparison|unassigned, ...}. Reads only the
    booking ID (and the channel, for logging a failure)."""
    try:
        booking_id = booking.get("booking_id")
        if not booking_id:
            raise ValueError("booking has no ID")
        if booking.get("simulate_assignment_failure"):
            # Demo/test hook: stands in for a real failure (e.g. the random
            # number service or the booking export erroring for one booking).
            raise RuntimeError("assignment service error")
        share = float(pilot_config.get("test_share", 0.5))
        draw = random.Random(f"{pilot_config.get('seed', 'pilot')}:{hotel_id}:{booking_id}").random()
        return {"group": GROUP_TEST if draw < share else GROUP_COMPARISON}
    except Exception as exc:  # any failure -> usual email, excluded from results
        return {"group": GROUP_UNASSIGNED, "error": str(exc), "channel": booking.get("channel") or "unknown"}


def usual_offer_decision(profile: dict, hotel_config: dict, group: str) -> tuple[dict, list[dict]]:
    """The hotel's usual single perk for a comparison-group (or unassigned)
    booking. The tool does not choose here; it only records what the hotel
    would have sent anyway. Same catalog price as everyone (R-ETH-03), and
    never below the minimum price (R-OPS-02).

    Returns (decision, eligible) where `eligible` holds only that perk, so
    the price and status show the same way as for a test-group offer."""
    perk_id = hotel_config.get("usual_offer")
    entry = next((p for p in hotel_config["perks"] if p["perk"] == perk_id), None)
    base = {"booking_id": profile["booking_id"], "flags": []}
    source = SOURCE_COMPARISON if group == GROUP_COMPARISON else SOURCE_UNASSIGNED
    if entry is None or entry["price"] < entry["min_price"]:
        return {**base, "perk": None, "source": "no_offer",
                "reason": "The hotel's usual offer is not set up (or is below its minimum price)."}, []
    status = "available" if entry["checkable"] else "request_only"
    eligible = [{
        "perk": entry["perk"], "display_name": entry["display_name"], "short_name": entry["short_name"],
        "price": entry["price"], "cost": entry["cost"], "min_price": entry["min_price"],
        "checkable": entry["checkable"], "status": status,
    }]
    reason = ("Hotel's usual offer (comparison group); not chosen by the tool."
              if group == GROUP_COMPARISON else
              "Hotel's usual offer: group assignment failed, so this booking is left out of the results.")
    return {**base, "perk": perk_id, "source": source, "status": status, "likelihood": None,
            "profit": entry["price"] - entry["cost"], "expected_profit": None, "reason": reason}, eligible
