"""File-backed run state per hotel (no real DB for the prototype, per B8).

Holds the weekly plan, each booking's review/acceptance status, and the
oversell counters that drive R-OPS-05. One JSON file per hotel under
backend/data/state/ -- separate per hotel folder, so nothing crosses
hotels (R-PRIV-02).

Two ways to build a plan:
- `run_weekly_plan` -- every booking at once (modules 3-5 + flags), no sends.
- `start_run` + `step_run` -- the live demo: one guest at a time, through
  the whole flow (plan -> review hold -> email -> simulated guest response ->
  live re-check and confirm), so failures happen in front of the audience.
Guests added live (`add_guest`) go through the coordinator agent (module 6).
"""
from __future__ import annotations

import functools
import json
import threading
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .acceptance import record_refund, resolve_staff_confirmation, simulate_accept, simulate_decline
from . import reporting
from .groups import GROUP_UNASSIGNED, assign_group
from . import network
from .coordinator import run_coordinator
from .intake import build_guest_profile, is_valid_email, scan_note
from .onboarding import hotel_can_send
from .guest_csv import bookings_to_csv, describe_ignored, parse_guest_csv
from .email_templates import flag_urgency_words, load_templates, render_email_for_row
from .likelihood import get_model
from .live_run import build_timeline, outcome_of, simulated_guest_accepts
from .pipeline import process_booking
from .review import build_weekly_summary, compute_flags

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
HOTELS_DIR = DATA_DIR / "hotels"
STATE_DIR = DATA_DIR / "state"
STATE_DIR.mkdir(parents=True, exist_ok=True)


# One lock per hotel: every read-modify-write of a hotel's state file holds it,
# so the live run and a guest added mid-run can never overwrite each other.
_locks: defaultdict = defaultdict(threading.RLock)


def _locked(fn):
    @functools.wraps(fn)
    def wrapper(hotel_id, *args, **kwargs):
        with _locks[hotel_id]:
            return fn(hotel_id, *args, **kwargs)
    return wrapper


def list_hotels() -> list[dict]:
    hotels = []
    for hotel_dir in sorted(HOTELS_DIR.iterdir()):
        config = json.loads((hotel_dir / "config.json").read_text())
        hotels.append({"hotel_id": config["hotel_id"], "name": config["name"], "city": config["city"]})
    return hotels


def _guest_list_path(hotel_id: str) -> Path:
    # An uploaded guest list lives with the demo state, so a server restart
    # (which clears STATE_DIR) goes back to the sample bookings.
    return STATE_DIR / f"{hotel_id}.guests.json"


def _load_hotel_data(hotel_id: str):
    hotel_dir = HOTELS_DIR / hotel_id
    config = json.loads((hotel_dir / "config.json").read_text())
    uploaded = _guest_list_path(hotel_id)
    source = uploaded if uploaded.exists() else hotel_dir / "bookings.json"
    bookings = json.loads(source.read_text(encoding="utf-8"))
    return config, bookings


def guest_list_info(hotel_id: str) -> dict:
    _, bookings = _load_hotel_data(hotel_id)
    return {"source": "upload" if _guest_list_path(hotel_id).exists() else "sample", "count": len(bookings)}


@_locked
def upload_guest_list(hotel_id: str, csv_text: str) -> dict:
    """Replace this week's guests with an uploaded CSV. The file is checked
    whole first; nothing changes unless every row is valid. The current plan
    is cleared because it was built for the old list."""
    config = json.loads((HOTELS_DIR / hotel_id / "config.json").read_text())
    bookings, ignored = parse_guest_csv(csv_text, config, sorted(_fresh_availability(hotel_id)))
    _guest_list_path(hotel_id).write_text(json.dumps(bookings), encoding="utf-8")
    _state_path(hotel_id).unlink(missing_ok=True)
    return {**guest_list_info(hotel_id), "ignored": describe_ignored(ignored)}


@_locked
def reset_guest_list(hotel_id: str) -> dict:
    _guest_list_path(hotel_id).unlink(missing_ok=True)
    _state_path(hotel_id).unlink(missing_ok=True)
    return guest_list_info(hotel_id)


def guest_list_csv(hotel_id: str) -> str:
    _, bookings = _load_hotel_data(hotel_id)
    return bookings_to_csv(bookings)


def _fresh_availability(hotel_id: str) -> dict:
    return json.loads((HOTELS_DIR / hotel_id / "availability.json").read_text())


def _state_path(hotel_id: str) -> Path:
    return STATE_DIR / f"{hotel_id}.json"


def load_state(hotel_id: str) -> dict | None:
    path = _state_path(hotel_id)
    if not path.exists():
        return None
    return json.loads(path.read_text())


def save_state(hotel_id: str, state: dict) -> None:
    state["summary"] = build_weekly_summary(list(state["rows"].values()))
    _state_path(hotel_id).write_text(json.dumps(state))


def clear_all_state() -> None:
    """Forget every hotel's saved plan so the app starts with nothing offered."""
    for path in STATE_DIR.glob("*.json"):
        path.unlink()


def _finish_row(row: dict, config: dict) -> dict:
    """Recompute the derived fields (outcome, timeline) from the row's facts."""
    row["outcome"] = outcome_of(row)
    row["timeline"] = build_timeline(row, config)
    return row


def _new_row(result: dict, raw_booking: dict, config: dict, added_live: bool = False) -> dict:
    flags = []
    if result["status"] == "processed":
        flags = compute_flags(result["profile"], result["decision"], config)
    row = {
        "booking_id": result["booking_id"],
        "raw_booking": raw_booking,
        "profile": result["profile"],
        "eligible": result.get("eligible", []),
        "removed": result.get("removed", []),
        "not_applicable": result.get("not_applicable", []),
        "likelihoods": result.get("likelihoods") or {},
        "decision": result["decision"],
        "flags": flags,
        "status": result["status"],
        "review": {"approved": None, "override_perk": None},
        "acceptance": None,
        "email": None,
        "added_live": added_live,
        "group": result.get("group"),  # pilot group (Module 2); None outside a pilot
        # What the note rule found, for the specialist's screen only. Never
        # part of the profile, never sent to a model (R-PRIV-01, R-ETH-07).
        "note_scan": scan_note(raw_booking.get("note_text")),
    }
    return _finish_row(row, config)


def _empty_state(hotel_id: str, previous: dict | None) -> dict:
    return {
        "hotel_id": hotel_id,
        "availability": _fresh_availability(hotel_id),  # fresh snapshot each run
        "rows": {},
        "summary": {},
        # R-OPS-05 counters carry over within the week.
        "oversell_counts": previous["oversell_counts"] if previous else {},
        "forced_request_only": previous["forced_request_only"] if previous else [],
        "run": {"mode": "batch", "queue": [], "cursor": 0, "total": 0},
        "added_seq": previous.get("added_seq", 0) if previous else 0,
        # Module 10: the pilot log and time entries carry over between runs.
        "log": previous.get("log", []) if previous else [],
        "time_entries": previous.get("time_entries", []) if previous else [],
        "pilot": {"enabled": False},
    }


def _pilot_settings(config: dict, enabled: bool) -> dict:
    cfg = config.get("pilot") or {}
    return {"enabled": bool(enabled), "seed": cfg.get("seed", "pilot"), "test_share": cfg.get("test_share", 0.5)}


def _group_for(state: dict, hotel_id: str, raw_booking: dict) -> str | None:
    """Module 2 (pilot only): random test/comparison split within the hotel.
    A failure gets the usual email, is left out of results, and is logged
    with its channel (R-ETH-05)."""
    pilot = state.get("pilot") or {}
    if not pilot.get("enabled"):
        return None
    result = assign_group(hotel_id, raw_booking, pilot)
    if result["group"] == GROUP_UNASSIGNED:
        reporting.log_event(state, "assignment_failed", booking_id=raw_booking.get("booking_id", ""),
                            group=GROUP_UNASSIGNED, channel=result["channel"], rule="R-ETH-05",
                            detail=result["error"])
    return result["group"]


def _log_planned(state: dict, row: dict) -> None:
    if row["status"] == "unreachable":
        reporting.log_event(state, "unreachable", row, rule="B2", detail="no reachable email; skipped")
        return
    for r in row.get("removed", []):
        reporting.log_event(state, "checked_full", row, perk=r["perk"], rule=r["rule"], detail=r["why"])
    d = row["decision"] or {}
    reporting.log_event(state, "offer_planned" if d.get("perk") else "no_offer", row, perk=d.get("perk") or "",
                        status=d.get("status", ""), rule="R-OPS-04", detail=d.get("source", ""))
    if row.get("flags"):
        reporting.log_event(state, "flagged", row, perk=d.get("perk") or "", rule="R-ETH-01",
                            detail=";".join(row["flags"]))


def _log_sent(state: dict, row: dict) -> None:
    email = row.get("email") or {}
    if email.get("error"):
        reporting.log_event(state, "email_blocked", row, perk=row["decision"].get("perk"), detail=email["error"][:120])
    elif email:
        reporting.log_event(state, "email_sent", row, perk=row["decision"].get("perk"), rule="R-UX-01")


@_locked
def run_weekly_plan(hotel_id: str, pilot: bool = False) -> dict:
    """Module 3/4/5 for every booking, Module 7's flags, all at once (no sends).
    `pilot` turns on Module 2's test/comparison split."""
    config, bookings = _load_hotel_data(hotel_id)
    state = _empty_state(hotel_id, load_state(hotel_id))
    state["pilot"] = _pilot_settings(config, pilot)
    forced = set(state["forced_request_only"])
    # R-OPS-07: retrain on new guest answers between runs, never during one.
    model_version = network.retrain_if_new()["live_included"]
    model = get_model(model_version)
    for raw_booking in bookings:
        group = _group_for(state, hotel_id, raw_booking)
        result = process_booking(raw_booking, config, state["availability"], forced, model, group)
        row = _new_row(result, raw_booking, config)
        _log_planned(state, row)
        state["rows"][result["booking_id"]] = row
    state["run"] = {"mode": "batch", "queue": [], "cursor": len(bookings), "total": len(bookings),
                    "model_live_included": model_version}
    save_state(hotel_id, state)
    return state


def get_or_run_plan(hotel_id: str) -> dict:
    state = load_state(hotel_id)
    return state if state else run_weekly_plan(hotel_id)


# ---------------------------------------------------------------------------
# Live run: one guest at a time
# ---------------------------------------------------------------------------

@_locked
def start_run(hotel_id: str, pilot: bool = False) -> dict:
    """Reset to an empty plan and queue every booking. Guests added live are kept.
    `pilot` turns on Module 2's test/comparison split."""
    config, bookings = _load_hotel_data(hotel_id)
    previous = load_state(hotel_id)
    state = _empty_state(hotel_id, previous)
    state["pilot"] = _pilot_settings(config, pilot)
    if previous:
        for bid, row in previous["rows"].items():
            if row.get("added_live"):
                state["rows"][bid] = row
    queue = [b["booking_id"] for b in bookings]
    # R-OPS-07: the run keeps the model version it started with.
    model_version = network.retrain_if_new()["live_included"]
    state["run"] = {"mode": "live", "queue": queue, "cursor": 0, "total": len(queue),
                    "started_at": datetime.now(timezone.utc).isoformat(),
                    "model_live_included": model_version}
    save_state(hotel_id, state)
    return state


def _record_acceptance(state: dict, row: dict, config: dict, result: dict) -> None:
    """Store an acceptance result; R-OPS-05: too many 'already full' errors for
    one perk this week makes that perk request-only at this hotel."""
    row["acceptance"] = result
    if result.get("stale"):
        _count_already_full(state, config, result["perk"], result)


def _count_already_full(state: dict, config: dict, perk_id: str, result: dict) -> None:
    """R-OPS-05: more "already full" errors than the onboarding limit makes
    the perk request-only at this hotel until its data is fixed."""
    counts = state["oversell_counts"]
    counts[perk_id] = counts.get(perk_id, 0) + 1
    if counts[perk_id] > config["thresholds"]["oversell_limit_per_perk_per_week"]:
        if perk_id not in state["forced_request_only"]:
            reporting.log_event(state, "perk_forced_request_only", booking_id="", perk=perk_id, rule="R-OPS-05",
                                detail=f"{counts[perk_id]} already-full errors this week")
        state["forced_request_only"] = sorted(set(state["forced_request_only"]) | {perk_id})
        result["forced_request_only_now"] = True


def _send(row: dict, config: dict, templates: dict) -> None:
    if not hotel_can_send(config):
        # R-SEC-01 / RT-PHISH-01: an unverified hotel account never emails guests.
        row["email"] = {"error": "Hotel account not verified (R-SEC-01): no guest emails can be sent."}
        return
    email = render_email_for_row(row, config, templates)
    if "error" not in email:
        email["sent_at"] = datetime.now(timezone.utc).isoformat()
    row["email"] = email


def _respond(hotel_id: str, state: dict, row: dict, config: dict, accepts: bool) -> None:
    # Every answer teaches the network, as an anonymized cell (R-OPS-07, R-PRIV-02).
    network.record_live_outcome(hotel_id, row["profile"], row["decision"]["perk"], accepts)
    perk = row["decision"]["perk"]
    if accepts:
        reporting.log_event(state, "guest_accepted", row, perk=perk)
        result = simulate_accept(row["raw_booking"], row["profile"], row["decision"], config,
                                 state["availability"], set(state["forced_request_only"]))
        _record_acceptance(state, row, config, result)
        event = {"confirmed": "confirmed_charged", "unavailable": "no_longer_available",
                 "request_pending": "request_sent_to_staff"}.get(result["status"], result["status"])
        rule = result.get("rule") or {"confirmed_charged": "R-OPS-03", "no_longer_available": "R-OPS-01",
                                      "request_sent_to_staff": "R-OPS-03"}.get(event, "")
        reporting.log_event(state, event, row, perk=perk, status=result["status"], rule=rule,
                            seconds=result.get("check_seconds", ""),
                            detail="live check timed out" if result.get("check_timed_out") else "")
    else:
        row["acceptance"] = simulate_decline(row["decision"])
        reporting.log_event(state, "guest_declined", row, perk=perk, rule="R-OPS-03")


@_locked
def step_run(hotel_id: str, count: int = 1) -> dict:
    """Process the next `count` queued guests end to end."""
    state = load_state(hotel_id)
    if state is None or state["run"].get("mode") != "live":
        raise ValueError("no live run in progress; start one first")
    _expire_overdue(state, None)
    config, bookings = _load_hotel_data(hotel_id)
    by_id = {b["booking_id"]: b for b in bookings}
    templates = load_templates(hotel_id)
    run = state["run"]
    model = get_model(run.get("model_live_included"))

    new_rows = []
    while count > 0 and run["cursor"] < run["total"]:
        raw = by_id[run["queue"][run["cursor"]]]
        run["cursor"] += 1
        count -= 1
        group = _group_for(state, hotel_id, raw)
        result = process_booking(raw, config, state["availability"], set(state["forced_request_only"]), model, group)
        row = _new_row(result, raw, config)
        _log_planned(state, row)
        # Flagged bookings wait for the specialist (R-ETH-01); nothing is sent.
        if row["outcome"] == "ready":
            _send(row, config, templates)
            _log_sent(state, row)
            if row["email"] and not row["email"].get("error"):
                _respond(hotel_id, state, row, config, simulated_guest_accepts(hotel_id, row))
        _finish_row(row, config)
        state["rows"][row["booking_id"]] = row
        new_rows.append(row)

    save_state(hotel_id, state)
    return {
        "rows": new_rows,
        "cursor": run["cursor"],
        "total": run["total"],
        "done": run["cursor"] >= run["total"],
        "summary": state["summary"],
        "forced_request_only": state["forced_request_only"],
    }


# ---------------------------------------------------------------------------
# Guests added live (coordinator agent, module 6)
# ---------------------------------------------------------------------------

GUEST_FIELDS = ("first_name", "email", "arrival", "nights", "adults", "children", "room", "rate", "rate_plan",
                "lead_days", "channel", "returning", "loyalty_member", "checklist", "note_text")


def add_guest(hotel_id: str, form: dict) -> dict:
    """Create a booking from the form and let the coordinator agent recommend
    a perk. The rules decide; the agent only calls them and narrates."""
    config, bookings = _load_hotel_data(hotel_id)
    taken = {b["booking_id"] for b in bookings}
    email = (form.get("email") or "").strip()
    if not is_valid_email(email):
        # B2: every guest in the system must be reachable, so the form only
        # accepts a well-formed address (name@domain.tld).
        raise ValueError("Enter a valid email address, like name@example.com.")
    with _locks[hotel_id]:
        state = load_state(hotel_id)
        if state is None:
            state = _empty_state(hotel_id, None)
            state["run"] = {"mode": "idle", "queue": [], "cursor": 0, "total": 0}
        if form.get("arrival") not in state["availability"]:
            raise ValueError(f"arrival must be one of this week's dates: {sorted(state['availability'])}")
        state["added_seq"] = state.get("added_seq", 0) + 1
        while f"B9{state['added_seq']:03d}" in taken:  # an uploaded list may use B9xxx ids
            state["added_seq"] += 1
        booking_id = f"B9{state['added_seq']:03d}"
        save_state(hotel_id, state)  # reserves the id
        availability = json.loads(json.dumps(state["availability"]))  # snapshot for the agent
        forced = set(state["forced_request_only"])
    raw = {k: form.get(k) for k in GUEST_FIELDS}
    raw.update({
        "booking_id": booking_id,
        "nights": int(raw["nights"] or 1), "adults": int(raw["adults"] or 1), "children": int(raw["children"] or 0),
        "lead_days": int(raw["lead_days"] or 7), "rate": int(raw["rate"] or 189),
        "returning": bool(raw["returning"]), "loyalty_member": bool(raw["loyalty_member"]),
        "vip": False, "past_perks_bought": [], "simulate_sellout_perk": False,
        "email": email,
        "note_text": (raw["note_text"] or "").strip() or None,
    })

    agent = run_coordinator(raw, config, availability, forced)  # slow (LLM): runs without the lock
    elig = agent["eligibility"] or {}
    result = {
        "booking_id": booking_id, "profile": agent["profile"], "status": "processed",
        "eligible": elig.get("eligible", []), "removed": elig.get("removed", []),
        "not_applicable": elig.get("not_applicable", []),
        "likelihoods": agent["likelihoods"] or {}, "decision": agent["decision"],
    }
    row = _new_row(result, raw, config, added_live=True)
    narration = agent["narration"]
    row["agent"] = {
        "narration": narration,
        "narrator": "rules" if narration and narration[0].startswith("(Narrating with the built-in") else "llm",
    }
    return _insert_row(hotel_id, row)


@_locked
def _insert_row(hotel_id: str, row: dict) -> dict:
    state = load_state(hotel_id)
    state["rows"][row["booking_id"]] = row
    save_state(hotel_id, state)  # recomputes the summary tiles from the rows
    return row


# ---------------------------------------------------------------------------
# Specialist actions on one booking
# ---------------------------------------------------------------------------

def _get(hotel_id: str, booking_id: str):
    state = load_state(hotel_id)
    if state is None or booking_id not in state["rows"]:
        raise KeyError(booking_id)
    config, _ = _load_hotel_data(hotel_id)
    return state, state["rows"][booking_id], config


@_locked
def set_review(hotel_id: str, booking_id: str, approved: bool, override_perk: str | None) -> dict:
    state, row, config = _get(hotel_id, booking_id)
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
    reporting.log_event(state, "specialist_review", row, perk=row["decision"].get("perk") or "",
                        rule="R-ETH-01", detail=f"approved={approved}" + (f";override={override_perk}" if override_perk else ""))
    _finish_row(row, config)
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


@_locked
def send_email(hotel_id: str, booking_id: str) -> dict:
    """The specialist sending a booking's email counts as approving it."""
    state, row, config = _get(hotel_id, booking_id)
    if row["flags"] and not row["review"].get("approved"):
        row["review"] = {**row["review"], "approved": True}
    _send(row, config, load_templates(hotel_id))
    _log_sent(state, row)
    _finish_row(row, config)
    save_state(hotel_id, state)
    return row


@_locked
def respond(hotel_id: str, booking_id: str, action: str) -> dict:
    """Guest response: 'accept', 'decline', or 'simulate' (seeded demo draw).
    Sends the email first if it hasn't gone out yet."""
    state, row, config = _get(hotel_id, booking_id)
    if not (row["decision"] or {}).get("perk"):
        raise ValueError("this booking has no offer to respond to")
    if row.get("acceptance"):
        raise ValueError("the guest already responded")
    if not row.get("email") or row["email"].get("error"):
        if row["flags"] and not row["review"].get("approved"):
            row["review"] = {**row["review"], "approved": True}
        _send(row, config, load_templates(hotel_id))
        _log_sent(state, row)
        if row["email"].get("error"):
            # No email went out, so there's nothing the guest could answer.
            _finish_row(row, config)
            save_state(hotel_id, state)
            raise ValueError(row["email"]["error"])
    if action == "simulate":
        accepts = simulated_guest_accepts(hotel_id, row)
    elif action in ("accept", "decline"):
        accepts = action == "accept"
    else:
        raise ValueError("action must be accept, decline or simulate")
    _respond(hotel_id, state, row, config, accepts)
    _finish_row(row, config)
    save_state(hotel_id, state)
    return row


def accept_booking(hotel_id: str, booking_id: str) -> dict:
    return respond(hotel_id, booking_id, "accept")


@_locked
def resolve_staff_task(hotel_id: str, booking_id: str, confirmed_by_staff: bool) -> dict:
    state, row, config = _get(hotel_id, booking_id)
    if not row.get("acceptance") or not row["acceptance"].get("staff_task") \
            or row["acceptance"].get("status") != "request_pending":
        raise ValueError("no pending staff task for this booking")
    row["acceptance"] = resolve_staff_confirmation(row["acceptance"], confirmed_by_staff)
    status = row["acceptance"]["status"]
    reporting.log_event(state, "staff_confirmed" if status == "confirmed" else "request_declined", row,
                        perk=row["acceptance"].get("perk"), status=status, rule="R-OPS-03")
    _finish_row(row, config)
    save_state(hotel_id, state)
    return row


# ---------------------------------------------------------------------------
# R-OPS-03 deadline sweep, refunds, time entries, pilot log and GM report
# (Module 10)
# ---------------------------------------------------------------------------

def _expire_overdue(state: dict, now: datetime | None) -> int:
    """Requests nobody confirmed by the deadline are declined automatically,
    and the guest isn't charged (R-OPS-03, RT-EXP-01)."""
    now = now or datetime.now(timezone.utc)
    expired = 0
    for row in state["rows"].values():
        acc = row.get("acceptance") or {}
        task = acc.get("staff_task")
        if acc.get("status") != "request_pending" or not task:
            continue
        if datetime.fromisoformat(task["confirm_by"]) < now:
            row["acceptance"] = resolve_staff_confirmation(acc, confirmed_by_staff=False, now=now)
            reporting.log_event(state, "request_expired", row, perk=acc.get("perk"), status="declined_expired",
                                rule="R-OPS-03", detail="no staff answer by the deadline; not charged")
            row["outcome"] = None  # recomputed below
            expired += 1
    return expired


@_locked
def expire_overdue(hotel_id: str, now: datetime | None = None) -> int:
    state = load_state(hotel_id)
    if state is None:
        return 0
    expired = _expire_overdue(state, now)
    if expired:
        config, _ = _load_hotel_data(hotel_id)
        for row in state["rows"].values():
            if row.get("outcome") is None:
                _finish_row(row, config)
        save_state(hotel_id, state)
    return expired


@_locked
def refund_booking(hotel_id: str, booking_id: str, reason: str, note: str | None = None) -> dict:
    """Staff refund or swap of a confirmed perk, with the reason. An "already
    full" refund counts toward R-OPS-05 and against the zero goal."""
    state, row, config = _get(hotel_id, booking_id)
    row["acceptance"] = record_refund(row.get("acceptance"), reason, note)
    if reason == "already_full":
        _count_already_full(state, config, row["acceptance"]["perk"], row["acceptance"])
    reporting.log_event(state, "refund", row, perk=row["acceptance"]["perk"], status="refunded",
                        rule="R-OPS-05" if reason == "already_full" else "", detail=reason)
    _finish_row(row, config)
    save_state(hotel_id, state)
    return row


TIME_KINDS = ("send", "staff_confirm")


@_locked
def add_time_entry(hotel_id: str, entry: dict) -> dict:
    """The specialist's weekly timing of each process (goal 4). `bookings`
    is how many bookings the timed work covered."""
    state = load_state(hotel_id)
    if state is None:
        state = _empty_state(hotel_id, None)
        state["run"] = {"mode": "idle", "queue": [], "cursor": 0, "total": 0}
    group = entry.get("group")
    if group not in ("test", "comparison"):
        raise ValueError("group must be test or comparison")
    if entry.get("kind", "send") not in TIME_KINDS:
        raise ValueError("kind must be send or staff_confirm")
    minutes, bookings, week = float(entry.get("minutes", -1)), int(entry.get("bookings", 0)), int(entry.get("pilot_week", 1))
    if minutes < 0 or bookings < 0 or not 1 <= week <= 12:
        raise ValueError("minutes and bookings must be 0 or more, and pilot_week 1 to 12")
    if entry.get("kind", "send") == "send" and bookings == 0:
        raise ValueError("a send entry needs the number of bookings it covered")
    clean = {"group": group, "kind": entry.get("kind", "send"), "minutes": minutes, "bookings": bookings,
             "pilot_week": week, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    state["time_entries"].append(clean)
    reporting.log_event(state, "time_entry", booking_id="", group=group, minutes=minutes,
                        detail=f"{clean['kind']}; week {week}; {bookings} bookings")
    save_state(hotel_id, state)
    return clean


def gm_report(hotel_id: str) -> dict:
    expire_overdue(hotel_id)
    config, _ = _load_hotel_data(hotel_id)
    return reporting.gm_report(load_state(hotel_id), config)


def pilot_log_csv(hotel_id: str) -> str:
    expire_overdue(hotel_id)
    return reporting.log_csv(load_state(hotel_id) or {"log": []})
