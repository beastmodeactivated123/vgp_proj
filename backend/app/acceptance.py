"""Module 9: Acceptance and confirmation (B4a step 10).

When a guest clicks accept, re-check availability before confirming
anything. Never confirm a checkable perk that's actually full (R-OPS-01).
Never charge until confirmed (R-OPS-03). If the live check can't complete
(R-PERF-02's 5-second budget -- modeled here as the date's availability
system being "down"), treat the perk as request-only instead of guessing.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

STATUS_CONFIRMED = "confirmed"
STATUS_UNAVAILABLE = "unavailable"
STATUS_REQUEST_PENDING = "request_pending"
STATUS_DECLINED_EXPIRED = "declined_expired"
STATUS_DECLINED = "declined"


def _is_request_only_now(perk_entry: dict, availability_record: dict | None, forced_request_only: set) -> bool:
    return (
        not perk_entry["checkable"]
        or perk_entry["perk"] in forced_request_only
        or availability_record is None
        or availability_record.get("status") == "down"
        or perk_entry["perk"] not in availability_record.get("perks", {})  # no reading = can't check (R-OPS-01)
    )


def simulate_accept(
    raw_booking: dict,
    profile: dict,
    decision: dict,
    hotel_config: dict,
    availability_by_date: dict,
    forced_request_only: set,
    now: datetime | None = None,
) -> dict:
    """Returns the acceptance result: status, guest_message, charged, and
    (for request-only perks) a staff confirmation task."""
    now = now or datetime.now(timezone.utc)
    perk_id = decision.get("perk")
    if not perk_id:
        return {"status": "no_offer", "guest_message": None, "charged": False}

    perk_entry = next(p for p in hotel_config["perks"] if p["perk"] == perk_id)
    stay_date = profile["arrival"]
    availability_record = availability_by_date.get(stay_date)

    if _is_request_only_now(perk_entry, availability_record, forced_request_only):
        hours = hotel_config["thresholds"]["request_confirmation_window_hours"]
        deadline = now + timedelta(hours=hours)
        return {
            "status": STATUS_REQUEST_PENDING,
            "perk": perk_id,
            "guest_message": f"We'll confirm your request within {hours} hours.",
            "charged": False,
            "staff_task": {
                "booking_id": profile["booking_id"],
                "perk": perk_id,
                "confirm_by": deadline.isoformat(),
            },
        }

    # Checkable and the system responded (R-PERF-02 within budget): re-check
    # live, the moment the guest clicked. A demo-only hook lets the generated
    # dataset simulate a slot selling out between send and accept
    # (RT-STALE-01) regardless of the static snapshot.
    slots_open = availability_record.get("perks", {}).get(perk_id, 0)
    sellout_hook = raw_booking.get("simulate_sellout_perk")
    sold_out = sellout_hook in (perk_id, "any") or slots_open <= 0

    if sold_out:
        return {
            "status": STATUS_UNAVAILABLE,
            "perk": perk_id,
            "guest_message": "Sorry, this offer is no longer available.",
            "charged": False,
            "stale": True,
        }

    availability_record["perks"][perk_id] = slots_open - 1  # consume the slot
    return {
        "status": STATUS_CONFIRMED,
        "perk": perk_id,
        "guest_message": f"You're all set: your {perk_entry['short_name']} is confirmed.",
        "charged": True,
        "amount": perk_entry["price"],
    }


def simulate_decline(decision: dict) -> dict:
    """The guest didn't take the offer. Nothing is confirmed or charged (R-OPS-03)."""
    return {"status": STATUS_DECLINED, "perk": decision.get("perk"),
            "guest_message": None, "charged": False}


def resolve_staff_confirmation(acceptance: dict, confirmed_by_staff: bool, now: datetime | None = None) -> dict:
    """R-OPS-03: a request confirmed by staff before the deadline gets
    charged; past the deadline (or declined), it's auto-declined, no charge."""
    now = now or datetime.now(timezone.utc)
    task = acceptance.get("staff_task")
    if not task:
        return acceptance

    deadline = datetime.fromisoformat(task["confirm_by"])
    if confirmed_by_staff and now <= deadline:
        return {**acceptance, "status": STATUS_CONFIRMED, "charged": True,
                "guest_message": "You're all set: your request is confirmed."}
    return {**acceptance, "status": STATUS_DECLINED_EXPIRED, "charged": False,
            "guest_message": "We're sorry, we couldn't confirm your request in time."}
