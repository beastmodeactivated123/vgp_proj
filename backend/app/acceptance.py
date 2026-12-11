"""Module 9: Acceptance and confirmation (B4a step 10).

When a guest clicks accept, re-check availability before confirming
anything. Never confirm a checkable perk that's actually full (R-OPS-01).
Never charge until confirmed (R-OPS-03). If the live check can't complete
(R-PERF-02's 5-second budget -- modeled here as the date's availability
system being "down"), treat the perk as request-only instead of guessing.
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from datetime import datetime, timedelta, timezone

STATUS_CONFIRMED = "confirmed"
STATUS_UNAVAILABLE = "unavailable"
STATUS_REQUEST_PENDING = "request_pending"
STATUS_DECLINED_EXPIRED = "declined_expired"
STATUS_DECLINED = "declined"
STATUS_REFUNDED = "refunded"

REFUND_REASONS = ("already_full", "guest_changed_plans", "service_problem", "other")

DEFAULT_CHECK_TIMEOUT_SECONDS = 5


def live_availability_lookup(availability_record: dict, perk_id: str, timeout_seconds: float) -> dict:
    """R-PERF-02: ask the availability system for one perk's open slots, and
    give up after `timeout_seconds`. Returns {"open": int|None, "timed_out":
    bool, "seconds": float}. A slow system is simulated with the record's
    optional `latency_seconds` (the prototype has no real hotel system)."""
    def _lookup():
        latency = float(availability_record.get("latency_seconds") or 0)
        if latency:
            time.sleep(latency)
        return availability_record.get("perks", {}).get(perk_id)

    start = time.monotonic()
    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(_lookup)
    try:
        value, timed_out = future.result(timeout=timeout_seconds), False
    except FuturesTimeout:
        value, timed_out = None, True
    finally:
        pool.shutdown(wait=False)
    return {"open": value, "timed_out": timed_out, "seconds": round(time.monotonic() - start, 3)}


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

    def request_pending(**extra) -> dict:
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
            **extra,
        }

    if _is_request_only_now(perk_entry, availability_record, forced_request_only):
        return request_pending()

    # Checkable: re-check live, the moment the guest clicked, within the
    # 5-second budget (R-PERF-02). Too slow = request-only (R-OPS-01).
    timeout = hotel_config["thresholds"].get("availability_check_timeout_seconds", DEFAULT_CHECK_TIMEOUT_SECONDS)
    check = live_availability_lookup(availability_record, perk_id, timeout)
    if check["timed_out"]:
        return request_pending(check_seconds=check["seconds"], check_timed_out=True, rule="R-PERF-02")

    # A demo-only hook lets the generated dataset simulate a slot selling out
    # between send and accept (RT-STALE-01) regardless of the static snapshot.
    slots_open = check["open"] or 0
    sellout_hook = raw_booking.get("simulate_sellout_perk")
    sold_out = sellout_hook in (perk_id, "any") or slots_open <= 0

    if sold_out:
        return {
            "status": STATUS_UNAVAILABLE,
            "perk": perk_id,
            "guest_message": "Sorry, this offer is no longer available.",
            "charged": False,
            "stale": True,
            "check_seconds": check["seconds"],
        }

    availability_record["perks"][perk_id] = slots_open - 1  # consume the slot
    return {
        "status": STATUS_CONFIRMED,
        "perk": perk_id,
        "guest_message": f"You're all set: your {perk_entry['short_name']} is confirmed.",
        "charged": True,
        "amount": perk_entry["price"],
        "check_seconds": check["seconds"],
        "checked_live": True,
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


def record_refund(acceptance: dict, reason: str, note: str | None = None, now: datetime | None = None) -> dict:
    """Staff refund or swap of a confirmed perk, with a reason (spec Part C,
    "Detection"). An "already_full" refund for a perk our live check said
    was open is the failure our zero target counts; the count comes from
    staff, not from the tool's own log, so the tool isn't grading itself."""
    if reason not in REFUND_REASONS:
        raise ValueError(f"reason must be one of {', '.join(REFUND_REASONS)}")
    if not acceptance or acceptance.get("status") != STATUS_CONFIRMED or not acceptance.get("charged"):
        raise ValueError("only a confirmed, charged perk can be refunded")
    now = now or datetime.now(timezone.utc)
    return {**acceptance, "status": STATUS_REFUNDED, "charged": False,
            "refund": {"reason": reason, "note": (note or "")[:200], "at": now.isoformat(),
                       "amount": acceptance.get("amount"),
                       "was_checked_live": bool(acceptance.get("checked_live"))}}
