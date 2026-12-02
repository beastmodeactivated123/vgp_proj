"""File-backed run state per hotel (no real DB for the prototype, per B8).

Holds the computed weekly plan, each booking's review/acceptance status, and
the oversell counters that drive R-OPS-05. One JSON file per hotel under
backend/data/state/ -- separate per hotel folder, so nothing crosses
hotels (R-PRIV-02).
"""
from __future__ import annotations

import json
from pathlib import Path

from .acceptance import simulate_accept
from .email_templates import flag_urgency_words, load_templates, render_email_for_row
from .pipeline import process_booking
from .review import build_weekly_summary, compute_flags

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
HOTELS_DIR = DATA_DIR / "hotels"
STATE_DIR = DATA_DIR / "state"
STATE_DIR.mkdir(parents=True, exist_ok=True)


def list_hotels() -> list[dict]:
    hotels = []
    for hotel_dir in sorted(HOTELS_DIR.iterdir()):
        config = json.loads((hotel_dir / "config.json").read_text())
        hotels.append({"hotel_id": config["hotel_id"], "name": config["name"], "city": config["city"]})
    return hotels


def _load_hotel_data(hotel_id: str):
    hotel_dir = HOTELS_DIR / hotel_id
    config = json.loads((hotel_dir / "config.json").read_text())
    bookings = json.loads((hotel_dir / "bookings.json").read_text())
    return config, bookings


def _state_path(hotel_id: str) -> Path:
    return STATE_DIR / f"{hotel_id}.json"


def load_state(hotel_id: str) -> dict | None:
    path = _state_path(hotel_id)
    if not path.exists():
        return None
    return json.loads(path.read_text())


def save_state(hotel_id: str, state: dict) -> None:
    _state_path(hotel_id).write_text(json.dumps(state, indent=2))


def run_weekly_plan(hotel_id: str) -> dict:
    """Module 3/4/5 for every booking, Module 7's flags, fresh each call.
    Keeps whatever oversell counters/forced-request-only perks the hotel had
    already accumulated this week."""
    config, bookings = _load_hotel_data(hotel_id)
    hotel_dir = HOTELS_DIR / hotel_id
    availability = json.loads((hotel_dir / "availability.json").read_text())  # fresh snapshot each run

    previous = load_state(hotel_id)
    oversell_counts = previous["oversell_counts"] if previous else {}
    forced_request_only = set(previous["forced_request_only"]) if previous else set()

    rows = {}
    for raw_booking in bookings:
        result = process_booking(raw_booking, config, availability, forced_request_only)
        flags = []
        if result["status"] == "processed":
            flags = compute_flags(result["profile"], result["decision"], config)
        rows[result["booking_id"]] = {
            "booking_id": result["booking_id"],
            "raw_booking": raw_booking,
            "profile": result["profile"],
            "eligible": result.get("eligible", []),
            "removed": result.get("removed", []),
            "likelihoods": result.get("likelihoods", {}),
            "decision": result["decision"],
            "flags": flags,
            "status": result["status"],
            "review": {"approved": None, "override_perk": None},
            "acceptance": None,
            "email": None,
        }

    summary = build_weekly_summary(list(rows.values()))

    state = {
        "hotel_id": hotel_id,
        "availability": availability,
        "rows": rows,
        "summary": summary,
        "oversell_counts": oversell_counts,
        "forced_request_only": sorted(forced_request_only),
    }
    save_state(hotel_id, state)
    return state


def get_or_run_plan(hotel_id: str) -> dict:
    state = load_state(hotel_id)
    return state if state else run_weekly_plan(hotel_id)


def set_review(hotel_id: str, booking_id: str, approved: bool, override_perk: str | None) -> dict:
    state = load_state(hotel_id)
    if state is None or booking_id not in state["rows"]:
        raise KeyError(booking_id)

    row = state["rows"][booking_id]
    row["review"] = {"approved": approved, "override_perk": override_perk}
    if override_perk:
        perk_entry = next(p for p in row["eligible"] if p["perk"] == override_perk)
        likelihood = row["likelihoods"].get(override_perk)
        profit = perk_entry["price"] - perk_entry["cost"]
        row["decision"] = {
            **row["decision"],
            "perk": override_perk,
            "source": "specialist_override",
            "status": perk_entry["status"],
            "likelihood": likelihood,
            "profit": profit,
            "expected_profit": round(likelihood * profit, 4) if likelihood is not None else None,
            "reason": "Perk changed by the specialist during review.",
        }

    save_state(hotel_id, state)
    return row


def get_templates_with_flags(hotel_id: str) -> dict:
    config, _ = _load_hotel_data(hotel_id)
    templates = load_templates(hotel_id)
    perk_names = {p["perk"]: p["display_name"] for p in config["perks"]}
    return {
        perk_id: {
            "perk_name": perk_names.get(perk_id, perk_id),
            "template": template,
            "urgency_flags": flag_urgency_words(template),
        }
        for perk_id, template in templates.items()
    }


def send_email(hotel_id: str, booking_id: str) -> dict:
    state = load_state(hotel_id)
    if state is None or booking_id not in state["rows"]:
        raise KeyError(booking_id)

    config, _ = _load_hotel_data(hotel_id)
    row = state["rows"][booking_id]
    templates = load_templates(hotel_id)
    email = render_email_for_row(row, config, templates)
    if "error" not in email:
        from datetime import datetime, timezone
        email["sent_at"] = datetime.now(timezone.utc).isoformat()
    row["email"] = email

    save_state(hotel_id, state)
    return row


def accept_booking(hotel_id: str, booking_id: str) -> dict:
    state = load_state(hotel_id)
    if state is None or booking_id not in state["rows"]:
        raise KeyError(booking_id)

    config, _ = _load_hotel_data(hotel_id)
    row = state["rows"][booking_id]
    forced_request_only = set(state["forced_request_only"])

    result = simulate_accept(
        row["raw_booking"], row["profile"], row["decision"], config,
        state["availability"], forced_request_only,
    )
    row["acceptance"] = result

    if result.get("stale"):
        perk_id = result["perk"]
        counts = state["oversell_counts"]
        counts[perk_id] = counts.get(perk_id, 0) + 1
        limit = config["thresholds"]["oversell_limit_per_perk_per_week"]
        if counts[perk_id] > limit:
            forced = set(state["forced_request_only"])
            forced.add(perk_id)
            state["forced_request_only"] = sorted(forced)

    save_state(hotel_id, state)
    return row


def resolve_staff_task(hotel_id: str, booking_id: str, confirmed_by_staff: bool) -> dict:
    from .acceptance import resolve_staff_confirmation

    state = load_state(hotel_id)
    if state is None or booking_id not in state["rows"]:
        raise KeyError(booking_id)

    row = state["rows"][booking_id]
    if not row.get("acceptance") or not row["acceptance"].get("staff_task"):
        raise ValueError("no pending staff task for this booking")

    row["acceptance"] = resolve_staff_confirmation(row["acceptance"], confirmed_by_staff)
    save_state(hotel_id, state)
    return row
