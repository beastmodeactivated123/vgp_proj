"""Module 6 (coordinator agent) tests.

Live OpenRouter calls are deliberately NOT part of this automated suite --
they're slow (~10-30s per booking) and depend on a real API key and network,
which would make the suite flaky and slow for grading. The real LLM
integration was verified manually (see trace_log.md) against B1042 and
confirmed: correct tool-call order, the reason field reproduced verbatim,
and a decision identical to the deterministic pipeline's.

What's covered here, with no network dependency: the tool session logic
(same code path the LLM drives), and -- most importantly -- that a decision
is always produced even when the LLM is unavailable or fails, since that's
the one guarantee CLAUDE.md requires (rules decide, not the model).
"""
import json
from pathlib import Path

import app.coordinator as coordinator_module
from app.coordinator import CoordinatorSession, run_coordinator

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "hotels"


def load_hotel(hotel_id):
    hotel_dir = DATA_DIR / hotel_id
    config = json.loads((hotel_dir / "config.json").read_text())
    bookings = {b["booking_id"]: b for b in json.loads((hotel_dir / "bookings.json").read_text())}
    availability = json.loads((hotel_dir / "availability.json").read_text())
    return config, bookings, availability


def test_session_tools_match_the_direct_pipeline_result():
    config, bookings, availability = load_hotel("H1")
    session = CoordinatorSession(bookings["B1042"], config, availability)

    eligibility = session.tool_check_eligibility()
    assert eligibility["removed"] == [{"perk": "spa_60", "rule": "R-OPS-01", "why": "full on 2026-12-12"}]

    likelihood_result = session.tool_predict_likelihood()
    assert set(likelihood_result["likelihoods"]) == {p["perk"] for p in eligibility["eligible"]}

    decision = session.tool_choose_perk()
    assert decision["perk"] == "upgrade"
    assert session.decision == decision  # session state updated


def test_run_coordinator_falls_back_without_an_api_key(monkeypatch):
    """No API key configured -> deterministic rule-based narrator, decision
    still produced."""
    monkeypatch.setattr(coordinator_module, "OPENROUTER_API_KEY", None)
    config, bookings, availability = load_hotel("H1")

    result = run_coordinator(bookings["B1042"], config, availability)

    assert result["decision"]["perk"] == "upgrade"
    assert any("rule-based narrator" in line for line in result["narration"])


def test_run_coordinator_falls_back_when_llm_call_raises(monkeypatch):
    """A network/API failure must never prevent a decision from being made
    (R-OPS-04: the rules always decide)."""
    monkeypatch.setattr(coordinator_module, "OPENROUTER_API_KEY", "fake-key-for-test")

    def boom(_messages):
        raise RuntimeError("simulated network failure")

    monkeypatch.setattr(coordinator_module, "_call_openrouter", boom)
    config, bookings, availability = load_hotel("H1")

    result = run_coordinator(bookings["B1042"], config, availability)

    assert result["decision"] is not None
    assert result["decision"]["perk"] == "upgrade"
    assert any("LLM call failed" in line for line in result["narration"])


def test_fallback_narrator_covers_segment_default_path(monkeypatch):
    monkeypatch.setattr(coordinator_module, "OPENROUTER_API_KEY", None)
    config, bookings, availability = load_hotel("H2")
    result = run_coordinator(bookings["B1077"], config, availability)

    assert result["decision"]["source"] == "segment_default"
    assert result["decision"]["perk"] == "late_checkout"
    assert any("segment default" in line for line in result["narration"])
