"""Network learning and the team-only Network page.

TC-NET-01  R-OPS-07, R-OPS-04   The model gets better week by week.
TC-NET-02  R-PRIV-02, R-OPS-07  Every hotel predicts better on the network than alone.
TC-NET-03  R-OPS-07, R-PRIV-01  Live answers are anonymized cells; retraining
                                 happens between runs, never during one.
TC-NET-04  R-OPS-07, R-OPS-01, R-OPS-02, R-ETH-03
                                 Retraining changes only likelihoods: same
                                 eligible perks, removals and prices.
RT-NETPRIV-01  R-PRIV-04, R-PRIV-02, R-PRIV-01
                                 The team view carries no names, emails, notes
                                 or booking IDs, and no hotel endpoint serves it.
"""
import json
from collections import defaultdict

import pytest
from fastapi.testclient import TestClient

from app import likelihood, network, state
from app.likelihood import LikelihoodModel, get_model, load_pooled_rows
from app.main import app
from app.pipeline import process_booking

client = TestClient(app)
CELL_KEYS = ("segment", "perk", "signal", "lead", "budget")


@pytest.fixture
def fresh_state(tmp_path, monkeypatch):
    """Isolated demo state, so live answers from other tests can't leak in."""
    monkeypatch.setattr(state, "STATE_DIR", tmp_path)
    likelihood._models.clear()
    yield tmp_path
    likelihood._models.clear()


def test_tc_net_01_model_improves_week_by_week():  # R-OPS-07, R-OPS-04
    weeks = network.load_learning_curve()["weeks"]
    assert len(weeks) == 12
    first, last = weeks[0]["overall"], weeks[-1]["overall"]
    assert last["prediction_error_pp"] < first["prediction_error_pp"] / 3
    assert last["profit_per_booking"] > first["profit_per_booking"]
    assert last["best_pick_share"] > first["best_pick_share"]
    # More data every week, and the profit-ranked picks beat the usual email.
    learned = [w["offers_learned_from"] for w in weeks]
    assert learned == sorted(learned)
    assert last["profit_per_booking"] > last["baseline_profit_per_booking"]
    assert last["profit_per_booking"] <= last["best_profit_per_booking"] + 1e-9


def test_tc_net_01_week_12_is_the_live_model(fresh_state):  # R-OPS-07
    """The 12 weeks add up to the pooled history, so week 12's numbers are
    exactly what the model the app runs on scores today."""
    week12 = network.load_learning_curve()["weeks"][-1]["overall"]
    assert network.evaluate_model(get_model(0))["overall"] == week12


def test_tc_net_02_history_sums_to_pool_and_network_beats_alone():  # R-PRIV-02
    history = json.loads((network.NETWORK_DIR / "pilot_history.json").read_text())
    totals = defaultdict(lambda: [0, 0])
    for r in history:
        t = totals[tuple(r[k] for k in CELL_KEYS)]
        t[0] += r["offered"]
        t[1] += r["accepted"]
    for c in load_pooled_rows():
        assert totals[tuple(c[k] for k in CELL_KEYS)] == [c["offered"], c["accepted"]]
        assert "hotel" not in c and "week" not in c  # the training pool stays anonymized

    for entry in network.load_learning_curve()["network_vs_alone"]:
        assert entry["network"]["prediction_error_pp"] < entry["alone"]["prediction_error_pp"], entry["hotel"]
        assert entry["own_offers"] < entry["network_offers"]


def test_tc_net_03_live_answers_are_anonymized_cells(fresh_state):  # R-OPS-07, R-PRIV-01
    state.start_run("H2")
    state.step_run("H2", 400)
    outcomes = network.load_live_outcomes()
    assert outcomes, "a full live run should produce guest answers"
    for o in outcomes:
        assert set(o) == {"hotel", "segment", "perk", "signal", "lead", "budget", "accepted"}
        assert o["hotel"] == network.hotel_letter("H2") == "B"
    # Training cells drop the hotel letter entirely.
    for c in network.live_training_cells(len(outcomes)):
        assert set(c) == {*CELL_KEYS, "offered", "accepted"}


def test_tc_net_03_retrains_between_runs_never_during(fresh_state):  # R-OPS-07
    st = state.start_run("H2")
    assert st["run"]["model_live_included"] == 0
    state.step_run("H2", 120)
    answered = len(network.load_live_outcomes())
    assert answered > 0
    # Answers mid-run don't retrain anything: the run keeps its version.
    assert network.current_live_included() == 0
    assert state.load_state("H2")["run"]["model_live_included"] == 0

    # Another hotel starting its weekly run retrains first.
    st5 = state.start_run("H5")
    assert st5["run"]["model_live_included"] == answered
    assert network.model_info()["version"] == 1
    # ...while H2's run in progress still uses the version it started with.
    assert state.load_state("H2")["run"]["model_live_included"] == 0
    # Nothing new: starting again does not bump the version.
    state.start_run("H5")
    assert network.model_info()["version"] == 1


def test_tc_net_04_retraining_changes_only_likelihoods(fresh_state):  # R-OPS-07, R-OPS-01, R-OPS-02, R-ETH-03
    config, bookings = state._load_hotel_data("H1")
    availability = state._fresh_availability("H1")
    # Lopsided made-up answers, so the retrained model is visibly different.
    for b in bookings[:60]:
        profile = process_booking(b, config, availability)["profile"]
        network.record_live_outcome("H1", profile, "late_checkout", accepted=False)
    network.retrain()
    before = LikelihoodModel(rows=load_pooled_rows())
    after = get_model()
    assert after is not before

    changed = False
    for b in bookings[:60]:
        r0 = process_booking(b, config, availability, model=before)
        r1 = process_booking(b, config, availability, model=after)
        assert r0["eligible"] == r1["eligible"]          # same prices, same statuses
        assert r0["removed"] == r1["removed"]            # same full / below-minimum removals
        changed |= r0["likelihoods"] != r1["likelihoods"]
    assert changed


def test_rt_netpriv_01_team_view_has_no_guest_or_hotel_identity(fresh_state):  # R-PRIV-04, R-PRIV-02, R-PRIV-01
    state.start_run("H1")
    state.step_run("H1", 150)
    body = client.get("/api/team/network")
    assert body.status_code == 200
    text = json.dumps(body.json())
    for hotel_id in network.hotel_ids():
        config, bookings = state._load_hotel_data(hotel_id)
        assert config["name"] not in text and config["website_domain"] not in text
        for b in bookings:
            assert b["booking_id"] not in text and b["email"] not in text
            if b.get("note_text"):
                assert b["note_text"] not in text
    assert set(body.json()["hotels"]) == {"A", "B", "C", "D", "E"}

    # No hotel endpoint serves the network view or its numbers.
    assert client.get("/api/hotels/H1/network").status_code == 404
    overview = json.dumps(client.get("/api/hotels/H1/overview").json())
    for word in ("pooled", "network_vs_alone", "pilot_weeks", "prediction_error"):
        assert word not in overview


def test_retrain_endpoint_learns_new_answers(fresh_state):  # R-OPS-07
    state.start_run("H3")
    state.step_run("H3", 200)
    pending = client.get("/api/team/network").json()["live"]["not_yet_learned"]
    assert pending > 0
    body = client.post("/api/team/network/retrain").json()
    assert body["live"]["not_yet_learned"] == 0
    assert body["model"]["live_included"] == pending
    assert body["model"]["history"][-1]["live_included"] == pending
