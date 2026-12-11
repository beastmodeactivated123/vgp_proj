"""Module 4 (likelihood model) tests. Not a Part C test (the model's own
predictions aren't rule-governed), but verifies the model actually learned
segment x perk affinity from the pooled history rather than just a global
average, and that it stays fast enough for R-PERF-01.
"""
import json
import time
from pathlib import Path

from app.likelihood import get_model

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def test_model_learns_segment_perk_affinity_not_just_global_average():  # Module 4, B2 pooled history
    model = get_model()

    couple_spa = model.predict("couple_weekend", ["spa_60"])["spa_60"]
    family_spa = model.predict("family_weekday", ["spa_60"])["spa_60"]
    assert couple_spa > family_spa * 3  # pooled data: couples ~12x more likely to take the spa

    business_wifi = model.predict("business", ["wifi_premium"])["wifi_premium"]
    business_spa = model.predict("business", ["spa_60"])["spa_60"]
    assert business_wifi > business_spa * 5  # business travelers favor wifi, not spa


def test_predictions_track_empirical_rates_within_a_fixed_hotel_catalog():  # Module 4, B2 pooled history
    """The neutral-context prediction (no signal, booked well ahead, flexible
    rate) tracks that pooled cell's empirical rate."""
    rows = json.loads((DATA_DIR / "pooled_acceptance_history.json").read_text())
    neutral = {(r["segment"], r["perk"]): r["accepted"] / r["offered"]
               for r in rows if not r["signal"] and r["lead"] == "long" and not r["budget"]}
    model = get_model()

    for segment, perk in [("couple_weekend", "spa_60"), ("solo_weekday", "late_checkout"), ("business", "wifi_premium")]:
        predicted = model.predict(segment, [perk])[perk]
        assert abs(predicted - neutral[(segment, perk)]) < 0.08


def test_context_moves_likelihood_in_the_learned_direction():
    """Checklist signal raises acceptance; a non-refundable (price-sensitive)
    booking lowers it for a big-ticket perk. Both come from booking details
    and checklist answers only (R-ETH-04)."""
    # A segment with a modest base rate, so the lift isn't hidden by
    # probabilities saturating near the top.
    model = get_model()
    plain = model.predict("solo_weekday", ["spa_60"])["spa_60"]
    with_signal = model.predict("solo_weekday", ["spa_60"], {"signal": {"spa_60": True}})["spa_60"]
    budget = model.predict("solo_weekday", ["spa_60"], {"budget": True})["spa_60"]
    assert with_signal > plain * 1.4
    assert budget < plain * 0.8


def test_predict_is_fast_enough_for_the_weekly_run_budget():
    """R-PERF-01: the weekly run for one hotel's ~250 bookings must finish in
    under 15 minutes -- this model must not be the bottleneck."""
    model = get_model()  # pays the one-time training cost outside the timed loop

    start = time.time()
    for _ in range(250):
        model.predict("couple_weekend", ["spa_60", "upgrade", "dinner_for_two", "wifi_premium", "bottle_of_wine"])
    elapsed = time.time() - start

    assert elapsed < 10  # 250 bookings' worth of predictions, generously under budget
