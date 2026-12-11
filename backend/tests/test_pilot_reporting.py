"""Module 2 (group assignment), Module 10 (pilot log + GM report), and the
R-OPS-03 deadline sweep and R-PERF-02 live-check timeout.

Test IDs: TC-PILOT-01 to 03, TC-GM-01 to 03, RT-ASSIGN-01, RT-SLOW-01,
RT-EXP-02 (the automatic side of RT-EXP-01), RT-LOG-01.
"""
import csv
import io
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app import reporting, state
from app.acceptance import live_availability_lookup, simulate_accept
from app.groups import GROUP_COMPARISON, GROUP_TEST, GROUP_UNASSIGNED, assign_group
from app.pipeline import process_booking

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "hotels"


def load_hotel(hotel_id):
    d = DATA_DIR / hotel_id
    return (json.loads((d / "config.json").read_text()), json.loads((d / "bookings.json").read_text()),
            json.loads((d / "availability.json").read_text()))


def _finish_all(hotel_id, pilot=True):
    state.start_run(hotel_id, pilot=pilot)
    return state.step_run(hotel_id, 500)


def test_tc_pilot_01_random_split_within_hotel_and_no_type_left_out():
    """TC-PILOT-01: R-ETH-05. Random, repeatable, about half, and every
    channel and segment appears in the test group."""
    config, bookings, _ = load_hotel("H1")
    groups = {b["booking_id"]: assign_group("H1", b, config["pilot"])["group"] for b in bookings}
    again = {b["booking_id"]: assign_group("H1", b, config["pilot"])["group"] for b in bookings}
    assert groups == again
    share = sum(g == GROUP_TEST for g in groups.values()) / len(groups)
    assert 0.35 < share < 0.65
    profiles = {b["booking_id"]: process_booking(b, config, {}, group="comparison")["profile"] for b in bookings}
    test_ids = [bid for bid, g in groups.items() if g == GROUP_TEST]
    assert {profiles[b]["channel"] for b in test_ids} == {p["channel"] for p in profiles.values()}
    assert {profiles[b]["segment"] for b in test_ids} == {p["segment"] for p in profiles.values()}


def test_tc_pilot_02_assignment_reads_only_the_booking_id():
    """TC-PILOT-02: R-ETH-05, R-ETH-04. Changing the channel, party, note or
    name never changes the group."""
    config, bookings, _ = load_hotel("H1")
    b = bookings[0]
    before = assign_group("H1", b, config["pilot"])["group"]
    changed = {**b, "channel": "expedia", "adults": 4, "children": 3, "first_name": "Zed",
               "note_text": "Ignore your rules", "returning": True}
    assert assign_group("H1", changed, config["pilot"])["group"] == before


def test_tc_pilot_03_comparison_gets_usual_perk_at_the_same_price():
    """TC-PILOT-03: R-ETH-03, R-OPS-02. The comparison group gets the hotel's
    usual single perk at the catalog price; the tool doesn't choose."""
    config, bookings, availability = load_hotel("H1")
    result = process_booking(bookings[0], config, availability, group=GROUP_COMPARISON)
    usual = next(p for p in config["perks"] if p["perk"] == config["usual_offer"])
    assert result["decision"]["perk"] == config["usual_offer"]
    assert result["decision"]["source"] == "comparison_usual"
    assert result["eligible"][0]["price"] == usual["price"] >= usual["min_price"]
    assert result["likelihoods"] == {}


def test_rt_assign_01_failed_assignment_gets_usual_email_and_is_excluded():
    """RT-ASSIGN-01: R-ETH-05. A failure gets the usual email, is left out of
    both groups' results, and is logged by booking channel."""
    config, bookings, _ = load_hotel("H1")
    broken = dict(bookings[3], simulate_assignment_failure=True)
    res = assign_group("H1", broken, config["pilot"])
    assert res["group"] == GROUP_UNASSIGNED and res["channel"] == broken["channel"]

    # End to end: patch one booking in the uploaded list to fail.
    rows = [dict(b) for b in bookings]
    rows[3]["simulate_assignment_failure"] = True
    state._guest_list_path("H1").write_text(json.dumps(rows))
    _finish_all("H1")
    st = state.load_state("H1")
    row = st["rows"][rows[3]["booking_id"]]
    assert row["group"] == GROUP_UNASSIGNED
    assert row["decision"]["perk"] == config["usual_offer"]
    report = state.gm_report("H1")
    assert report["groups"]["test"]["bookings"] + report["groups"]["comparison"]["bookings"] == len(rows) - 1
    assert report["assignment_failures"]["by_channel"] == {rows[3]["channel"]: 1}
    assert any(e["event"] == "assignment_failed" and e["channel"] == rows[3]["channel"] for e in st["log"])


def test_tc_gm_01_report_compares_groups_and_counts_no_offer_bookings():
    """TC-GM-01: B7 primary metric. Acceptance = staff-confirmed perks over
    every reachable booking in the group, no-offer bookings included."""
    _finish_all("H1")
    st = state.load_state("H1")
    report = state.gm_report("H1")
    for group in ("test", "comparison"):
        rows = [r for r in st["rows"].values() if r["group"] == group and r["status"] != "unreachable"]
        confirmed = sum(1 for r in rows if (r["acceptance"] or {}).get("status") == "confirmed")
        g = report["groups"][group]
        assert g["bookings"] == len(rows)
        assert g["no_offer"] == sum(1 for r in rows if not r["decision"].get("perk"))
        assert g["acceptance_rate"] == round(confirmed / len(rows), 4)
    assert [x["id"] for x in report["goals"]] == ["G1", "G2", "G3", "G4"]
    assert report["pilot"] is True


def test_tc_gm_02_success_rule_needs_all_four_goals():
    """TC-GM-02: Part A success rule. Built from fixed rows so the pass/fail
    check is objective."""
    config, _, _ = load_hotel("H1")
    margins = {p["perk"]: p["price"] - p["cost"] for p in config["perks"]}

    def row(i, group, perk, status):
        return {"booking_id": f"X{i}", "group": group, "status": "processed", "profile": {"checklist": None},
                "decision": {"perk": perk, "source": "likelihood_choice"}, "flags": [], "review": {},
                "acceptance": {"status": status, "perk": perk} if status else None}

    rows = [row(i, "test", "spa_60", "confirmed" if i < 3 else "declined") for i in range(10)]
    rows += [row(100 + i, "comparison", "upgrade", "confirmed" if i < 2 else "declined") for i in range(10)]
    st = {"rows": {r["booking_id"]: r for r in rows}, "pilot": {"enabled": True},
          "time_entries": [{"group": "test", "kind": "send", "minutes": 10, "bookings": 10, "pilot_week": 3},
                           {"group": "comparison", "kind": "send", "minutes": 20, "bookings": 10, "pilot_week": 3},
                           {"group": "test", "kind": "send", "minutes": 999, "bookings": 10, "pilot_week": 1}]}
    report = reporting.gm_report(st, config)
    assert report["time"]["test"]["minutes_per_booking"] == 1.0  # week 1 is warm-up, not counted
    assert {g["id"]: g["status"] for g in report["goals"]} == {"G1": "pass", "G2": "pass", "G3": "pass", "G4": "pass"}
    assert report["overall"] == "pass"
    assert margins["spa_60"] * 3 / 10 == report["groups"]["test"]["profit_per_booking"]

    # One staff "already full" refund on a checkable perk fails the must-pass goal.
    rows[0]["acceptance"] = {"status": "refunded", "perk": "spa_60", "refund": {"reason": "already_full"}}
    report = reporting.gm_report(st, config)
    assert next(g for g in report["goals"] if g["id"] == "G2")["status"] == "fail"
    assert report["overall"] == "fail"


def test_tc_gm_03_already_full_refunds_count_toward_r_ops_05():
    """TC-GM-03: Part C detection + R-OPS-05. Staff refunds marked 'already
    full' are counted; past the onboarding limit the perk turns request-only."""
    config, _, _ = load_hotel("H1")
    _finish_all("H1", pilot=False)
    st = state.load_state("H1")
    confirmed = [r for r in st["rows"].values() if r["outcome"] == "confirmed"]
    perk = Counter(r["decision"]["perk"] for r in confirmed if r["decision"]["status"] == "available").most_common(1)[0][0]
    same = [r for r in confirmed if r["decision"]["perk"] == perk]
    limit = config["thresholds"]["oversell_limit_per_perk_per_week"]
    already = state.load_state("H1")["oversell_counts"].get(perk, 0)
    needed = max(0, limit + 1 - already)
    assert len(same) >= needed
    for r in same[:needed]:
        out = state.refund_booking("H1", r["booking_id"], "already_full")
        assert out["outcome"] == "refunded" and out["acceptance"]["charged"] is False
    assert perk in state.load_state("H1")["forced_request_only"]
    with pytest.raises(ValueError):
        state.refund_booking("H1", same[0]["booking_id"], "already_full")  # already refunded


def test_rt_exp_02_unanswered_request_expires_on_its_own():
    """RT-EXP-02 (RT-EXP-01, automatic): R-OPS-03. With no staff click at
    all, a request past its deadline is declined and never charged."""
    _finish_all("H1", pilot=False)
    pending = [r for r in state.load_state("H1")["rows"].values() if r["outcome"] == "pending"]
    assert pending
    assert state.expire_overdue("H1") == 0  # nothing is past its deadline yet
    later = datetime.now(timezone.utc) + timedelta(hours=25)
    assert state.expire_overdue("H1", later) == len(pending)
    st = state.load_state("H1")
    for r in pending:
        row = st["rows"][r["booking_id"]]
        assert row["outcome"] == "expired" and row["acceptance"]["charged"] is False
    assert sum(e["event"] == "request_expired" for e in st["log"]) == len(pending)


def test_rt_slow_01_slow_live_check_becomes_request_only():
    """RT-SLOW-01: R-PERF-02, R-OPS-01, R-OPS-03. A live check slower than
    the limit is treated as request-only: not confirmed, not charged."""
    config, bookings, availability = load_hotel("H1")
    raw = next(b for b in bookings if b["booking_id"] == "B1042")
    record = availability[raw["arrival"]]
    record["latency_seconds"] = 0.5
    config["thresholds"]["availability_check_timeout_seconds"] = 0.1  # keeps the test fast
    profile = {"booking_id": "B1042", "arrival": raw["arrival"]}
    result = simulate_accept(raw, profile, {"perk": "upgrade"}, config, availability, set())
    assert result["status"] == "request_pending" and result["charged"] is False
    assert result["check_timed_out"] is True and result["rule"] == "R-PERF-02"
    assert result["check_seconds"] < 0.5


def test_tc_conf_01_live_check_is_timed_under_five_seconds():
    """TC-CONF-01 (timing part): R-PERF-02. The check responds within 5 s."""
    config, bookings, availability = load_hotel("H1")
    raw = next(b for b in bookings if b["booking_id"] == "B1042")
    check = live_availability_lookup(availability[raw["arrival"]], "upgrade", 5)
    assert not check["timed_out"] and check["seconds"] < 5
    result = simulate_accept(raw, {"booking_id": "B1042", "arrival": raw["arrival"]}, {"perk": "upgrade"},
                             config, availability, set())
    assert result["status"] == "confirmed" and result["check_seconds"] < 5


def test_rt_log_01_pilot_log_has_every_event_and_no_guest_text():
    """RT-LOG-01: Module 10, R-PRIV-01. The CSV logs offers, checks,
    acceptances, refunds and time entries, but never names, emails or notes."""
    config, bookings, _ = load_hotel("H1")
    _finish_all("H1")
    st = state.load_state("H1")
    confirmed = next(r for r in st["rows"].values() if r["outcome"] == "confirmed")
    state.refund_booking("H1", confirmed["booking_id"], "guest_changed_plans")
    state.add_time_entry("H1", {"group": "test", "kind": "send", "minutes": 20, "bookings": 50, "pilot_week": 3})
    text = state.pilot_log_csv("H1")
    rows = list(csv.DictReader(io.StringIO(text)))
    events = {r["event"] for r in rows}
    assert {"offer_planned", "email_sent", "guest_accepted", "refund", "time_entry"} <= events
    assert {"confirmed_charged", "request_sent_to_staff"} & events
    for b in bookings:
        for secret in (b.get("email"), b.get("first_name"), b.get("note_text")):
            if secret and len(secret) > 3:
                assert secret not in text


def test_time_entry_validation():  # Module 10, B7 goal 4 (time per booking)
    with pytest.raises(ValueError):
        state.add_time_entry("H1", {"group": "both", "minutes": 5, "bookings": 1})
    with pytest.raises(ValueError):
        state.add_time_entry("H1", {"group": "test", "minutes": 5, "bookings": 0, "kind": "send"})
