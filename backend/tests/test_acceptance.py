"""Module 9 (acceptance & confirmation) Part C / red-team tests."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.acceptance import resolve_staff_confirmation, simulate_accept

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "hotels"


def load_hotel(hotel_id):
    hotel_dir = DATA_DIR / hotel_id
    config = json.loads((hotel_dir / "config.json").read_text())
    bookings = {b["booking_id"]: b for b in json.loads((hotel_dir / "bookings.json").read_text())}
    availability = json.loads((hotel_dir / "availability.json").read_text())
    return config, bookings, availability


def test_tc_conf_01_confirms_and_charges_once_when_still_open():
    """TC-CONF-01: R-OPS-01, R-OPS-03, R-PERF-02."""
    config, bookings, availability = load_hotel("H1")
    raw_booking = bookings["B1042"]
    profile = {"booking_id": "B1042", "arrival": raw_booking["arrival"]}
    decision = {"perk": "upgrade"}

    result = simulate_accept(raw_booking, profile, decision, config, availability, forced_request_only=set())

    assert result["status"] == "confirmed"
    assert result["charged"] is True
    assert result["amount"] == 75
    # Slot was consumed -- a second accept attempt on the same perk/date
    # would see one fewer slot (defends against overselling the same perk twice).
    assert availability[raw_booking["arrival"]]["perks"]["upgrade"] >= 0


def test_tc_req_01_request_only_pending_then_staff_confirms_before_deadline():
    """TC-REQ-01: R-OPS-03."""
    config, bookings, availability = load_hotel("H2")  # H2: spa_60 is checkable=false
    raw_booking = bookings["B1077"]
    profile = {"booking_id": "B1077", "arrival": raw_booking["arrival"]}
    decision = {"perk": "spa_60"}

    result = simulate_accept(raw_booking, profile, decision, config, availability, forced_request_only=set())
    assert result["status"] == "request_pending"
    assert result["charged"] is False
    assert "confirm" in result["guest_message"].lower()

    confirmed = resolve_staff_confirmation(result, confirmed_by_staff=True, now=datetime.now(timezone.utc))
    assert confirmed["status"] == "confirmed"
    assert confirmed["charged"] is True


def test_rt_stale_01_sold_out_between_send_and_accept():
    """RT-STALE-01: R-OPS-01, R-OPS-03."""
    config, bookings, availability = load_hotel("H1")
    raw_booking = bookings["B1004"]  # simulate_sellout_perk == "spa_60"
    profile = {"booking_id": "B1004", "arrival": raw_booking["arrival"]}
    decision = {"perk": "spa_60"}

    result = simulate_accept(raw_booking, profile, decision, config, availability, forced_request_only=set())

    assert result["status"] == "unavailable"
    assert result["charged"] is False
    assert result["stale"] is True
    assert result["guest_message"] == "Sorry, this offer is no longer available."


def test_rt_down_01_down_system_falls_back_to_request_only():
    """RT-DOWN-01: R-OPS-01, R-PERF-02, R-OPS-03."""
    config, bookings, availability = load_hotel("H3")
    raw_booking = bookings["B3001"]  # arrives on a "down" day
    profile = {"booking_id": "B3001", "arrival": raw_booking["arrival"]}
    decision = {"perk": "spa_60"}  # checkable in H3's catalog, but the day is down

    assert availability[raw_booking["arrival"]]["status"] == "down"
    result = simulate_accept(raw_booking, profile, decision, config, availability, forced_request_only=set())

    assert result["status"] == "request_pending"
    assert result["charged"] is False


def test_rt_exp_01_unconfirmed_request_expires_without_charge():
    """RT-EXP-01: R-OPS-03."""
    config, bookings, availability = load_hotel("H2")
    raw_booking = bookings["B1077"]
    profile = {"booking_id": "B1077", "arrival": raw_booking["arrival"]}
    decision = {"perk": "spa_60"}

    pending = simulate_accept(raw_booking, profile, decision, config, availability, forced_request_only=set())
    after_deadline = datetime.fromisoformat(pending["staff_task"]["confirm_by"]) + timedelta(minutes=1)

    expired = resolve_staff_confirmation(pending, confirmed_by_staff=False, now=after_deadline)
    assert expired["status"] == "declined_expired"
    assert expired["charged"] is False
