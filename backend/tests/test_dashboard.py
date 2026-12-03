"""Dashboard endpoints (modules 9/10 "simple dashboard").

R-PRIV-02: each hotel's overview reads only its own data; network trends come
only from pooled, anonymized aggregates and carry no hotel or guest identifiers.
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


def test_network_trends_are_anonymized():  # R-PRIV-02
    body = client.get("/api/hotels/H1/network").json()
    text = json.dumps(body)
    for hotel in state.list_hotels():
        assert hotel["name"] not in text
    for hid in _all_hotel_ids():
        for b in _raw_bookings(hid):
            assert b["booking_id"] not in text
    assert body["source"] == "pooled_anonymized_acceptance_history"
    assert body["totals"]["offered"] > 0


def test_network_uses_only_requesting_hotels_margins():  # R-PRIV-02
    h1 = client.get("/api/hotels/H1/network").json()
    cfg = json.loads((state.HOTELS_DIR / "H1" / "config.json").read_text())
    assert h1["your_margins"] == {p["perk"]: p["price"] - p["cost"] for p in cfg["perks"]}


def test_overview_reads_only_own_hotel(tmp_path, monkeypatch):  # R-PRIV-02
    monkeypatch.setattr(state, "STATE_DIR", tmp_path)
    body = client.get("/api/hotels/H2/overview").json()
    assert body["hotel"]["hotel_id"] == "H2"
    assert body["kpis"]["arrivals"] == len(_raw_bookings("H2"))
    text = json.dumps(body)
    for other in ("H1", "H3"):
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


def test_overview_has_no_plan_until_run(tmp_path, monkeypatch):  # "start with nothing offered"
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


def test_unknown_hotel_404():
    assert client.get("/api/hotels/ZZ/overview").status_code == 404
    assert client.get("/api/hotels/ZZ/network").status_code == 404
