"""Dashboard endpoints (modules 9/10 "simple dashboard").

R-PRIV-02: each hotel's overview reads only its own data. Pooled acceptance
history is used only to train the likelihood model and is never shown (spec B2).
R-PRIV-01 / R-ETH-04: no note text, names or emails reach the dashboard.
"""
import json

from fastapi.testclient import TestClient

from app import state
from app.main import app

client = TestClient(app)


def _all_hotel_ids():
    return [h["hotel_id"] for h in state.list_hotels()]


def _raw_bookings(hotel_id):
    return json.loads((state.HOTELS_DIR / hotel_id / "bookings.json").read_text())


def test_pooled_history_not_exposed_to_hotels():  # R-PRIV-02, R-PRIV-04, spec B2
    """Pooled acceptance history trains the likelihood model and appears only
    on the team-only Network page (/api/team/...), never under a hotel."""
    assert client.get("/api/hotels/H1/network").status_code == 404
    body = json.dumps(client.get("/api/hotels/H1/overview").json())
    assert "pooled" not in body


def test_overview_reads_only_own_hotel(tmp_path, monkeypatch):  # R-PRIV-02
    monkeypatch.setattr(state, "STATE_DIR", tmp_path)
    body = client.get("/api/hotels/H2/overview").json()
    assert body["hotel"]["hotel_id"] == "H2"
    assert body["kpis"]["arrivals"] == len(_raw_bookings("H2"))
    text = json.dumps(body)
    for other in ("H1", "H3", "H4", "H5"):
        cfg = json.loads((state.HOTELS_DIR / other / "config.json").read_text())
        assert cfg["name"] not in text


def test_overview_never_exposes_notes_names_or_emails(tmp_path, monkeypatch):  # R-PRIV-01, R-ETH-04
    monkeypatch.setattr(state, "STATE_DIR", tmp_path)
    state.run_weekly_plan("H1")
    body = client.get("/api/hotels/H1/overview").json()
    text = json.dumps(body)
    for b in _raw_bookings("H1"):
        if b.get("note_text"):
            assert b["note_text"] not in text
        assert b["email"] is None or b["email"] not in text
        assert f'"{b["first_name"]}"' not in text
        assert b["booking_id"] not in text
    assert body["plan"]["offers"] > 0


def test_overview_has_no_plan_until_run(tmp_path, monkeypatch):  # Module 7, B3 weekly summary: "start with nothing offered"
    monkeypatch.setattr(state, "STATE_DIR", tmp_path)
    assert client.get("/api/hotels/H1/plan").json() is None
    assert client.get("/api/hotels/H1/overview").json()["plan"] is None


def test_profit_choice_beats_easiest_yes(tmp_path, monkeypatch):  # R-OPS-04
    monkeypatch.setattr(state, "STATE_DIR", tmp_path)
    for hid in _all_hotel_ids():
        plan = client.get(f"/api/hotels/{hid}/overview").json()["plan"]
        assert plan is None
        state.run_weekly_plan(hid)
        plan = client.get(f"/api/hotels/{hid}/overview").json()["plan"]
        assert plan["total_expected_profit"] >= plan["easiest_yes_expected_profit"]


def test_unknown_hotel_404():  # Module 7; R-PRIV-02: only a known hotel's own workspace is served
    assert client.get("/api/hotels/ZZ/overview").status_code == 404


def test_profit_breakdown_is_summed_from_the_plan(tmp_path, monkeypatch):  # R-OPS-04, R-OPS-03
    """Every profit figure on the Overview is recomputed here straight from
    the saved rows and the hotel's own prices; none is typed in by hand."""
    monkeypatch.setattr(state, "STATE_DIR", tmp_path)
    state.start_run("H1")
    out = {"done": False}
    while not out["done"]:
        out = state.step_run("H1", 100)
    plan_state = state.load_state("H1")
    stats = client.get("/api/hotels/H1/overview").json()["plan"]
    cfg = json.loads((state.HOTELS_DIR / "H1" / "config.json").read_text())
    margin = {p["perk"]: p["price"] - p["cost"] for p in cfg["perks"]}
    rows = [r for r in plan_state["rows"].values() if r["decision"] and r["decision"].get("perk")]

    expected = 0.0
    for r in rows:
        d = r["decision"]
        lk = d["likelihood"] if d.get("likelihood") is not None else r["likelihoods"].get(d["perk"], 0)
        expected += margin[d["perk"]] * lk
    assert abs(stats["total_expected_profit"] - expected) < 0.05
    assert stats["offers"] == len(rows)

    confirmed = sum(margin[r["decision"]["perk"]] for r in rows if r["outcome"] == "confirmed")
    pending = sum(margin[r["decision"]["perk"]] for r in rows if r["outcome"] == "pending")
    assert stats["confirmed_profit"] == round(confirmed, 2) and stats["pending_profit"] == round(pending, 2)
    by_perk = stats["accepted_by_perk"]
    assert round(sum(v["confirmed_profit"] for v in by_perk.values()), 2) == stats["confirmed_profit"]
    assert sum(v["confirmed"] for v in by_perk.values()) == stats["outcomes"].get("confirmed", 0)
    assert 0 <= stats["changed_by_profit"] <= stats["model_ranked_offers"] <= stats["offers"]
    assert stats["total_expected_profit"] >= stats["easiest_yes_expected_profit"]


def test_adding_a_guest_moves_every_count_by_one(tmp_path, monkeypatch):  # R-PRIV-02, B2
    """Counts are derived from data: adding one guest raises arrivals, the
    party mix and the plan totals by exactly one."""
    from app import coordinator
    monkeypatch.setattr(state, "STATE_DIR", tmp_path)
    monkeypatch.setattr(coordinator, "OPENROUTER_API_KEY", None)
    before = client.get("/api/hotels/H1/overview").json()
    form = {"first_name": "Dana", "email": "dana@example.com", "arrival": "2026-12-12", "adults": 2, "children": 0,
            "checklist": {"trip_purpose": "leisure", "interests": ["dining"], "celebrating": "no"}}
    assert client.post("/api/hotels/H1/guests", json=form).status_code == 200
    after = client.get("/api/hotels/H1/overview").json()
    assert after["kpis"]["arrivals"] == before["kpis"]["arrivals"] + 1
    assert sum(after["party_mix"].values()) == sum(before["party_mix"].values()) + 1
    day = lambda o: next(r for r in o["arrivals_by_day"] if r["date"] == "2026-12-12")
    assert sum(v for k, v in day(after).items() if k not in ("date", "weekday")) == \
        sum(v for k, v in day(before).items() if k not in ("date", "weekday")) + 1
    assert after["plan"]["processed"] == 1 and after["plan"]["total"] == 1
    plan = client.get("/api/hotels/H1/plan").json()
    assert sum(v for k, v in plan["summary"].items() if k not in ("no_offer", "flagged", "unreachable")) \
        + plan["summary"]["no_offer"] == 1
